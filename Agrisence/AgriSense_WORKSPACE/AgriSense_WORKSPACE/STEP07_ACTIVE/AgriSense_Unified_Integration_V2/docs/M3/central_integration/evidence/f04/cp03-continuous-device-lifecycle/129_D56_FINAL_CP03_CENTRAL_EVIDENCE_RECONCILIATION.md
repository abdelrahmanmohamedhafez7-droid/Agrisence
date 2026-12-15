# Directive 56 — Finite Final CP03 Central Evidence Reconciliation (`ADDITIVE_EVIDENCE_ONLY`)
`CHECKPOINT=F04_CP03_OWNER_AUTHORIZATION_IMPLEMENTATION`  `CENTRAL_PROMOTION=DEFERRED`  `CP03_FINAL_ACCEPTANCE=OPEN_PENDING_FINAL_RECONCILIATION`  `EXECUTION_BRANCH=arena/803721a2-agrisence`  `BASE_D55_COMMIT=6aa76ac067d43dc5d85ad347c25b514bd3164971` (`tree b301491e76db81b9a6ecf0abdcb63eeb2d2b3268`, `parent 4b32f5f66e00504697cacda724d0a10b5c39033c`)  `COMPANION_LEDGER_JSON=129_D56_CONTROL_LEDGER_AND_INVENTORY.json`

---
## 1. Entry, Workspace Survival, Runtime Status & Bounded D55 Acceptance (Sections 1–3)
- **Authenticated Remote Anchor (`gh api` verified prior to D56 publication):**
  - `origin/arena/803721a2-agrisence` = `6aa76ac067d43dc5d85ad347c25b514bd3164971` (`tree b301491e76db81b9a6ecf0abdcb63eeb2d2b3268`, `parent 4b32f5f66e00504697cacda724d0a10b5c39033c`).
  - Protected `origin/arena/b7904c38-agrisence` = `3649cc69e16ecd49d80ca08a0bf806738a1f888f` (UNTOUCHED).
  - Protected `origin/main` = `d80f903eb4d980c8e21d64447c31fc904f860a86` (UNTOUCHED).
- **Container / Local Worktree Survival Anomaly & Non-Destructive Handling:**
  - Upon D56 container entry, the sandbox container had cycled onto shallow base commit `a3d19838a21d3171170545d561fcf727a41a894f` (`146` dirty/untracked local status paths including 3 stale Patch 59 D48 overlay files, `842` files absent locally vs `6aa76ac0`), and `/home/user/p1-runtime-d53` + `/home/user/p1-broker-d53` were absent from `/home/user`.
  - Per Directive 56 Section 3, **zero** destructive `git reset` or `git clean` was performed, **zero** unauthorized runtime rebuild was attempted, and stale Patch 59 (`SHA-256 9751c4943a3e6e863aeab49edcdf5aca11b8248bdeee3bbe0c5d22ce3614125c`, `62,278,891` bytes, `8,044` diff sections) was **STRICTLY REJECTED** and never applied or cited.
  - All forensic audits in D56 were executed against a read-only `git archive` export of authenticated commit `6aa76ac067d43dc5d85ad347c25b514bd3164971`, and additive D56 publication was constructed cleanly on top of parent `6aa76ac067d43dc5d85ad347c25b514bd3164971` via non-destructive Git index plumbing.
- **Bounded Central D55 Acceptance Preserved (`F04_D56_D55_BOUNDED_EXECUTION_ACCEPTANCE_01`):**
  - `D55_A06_ENTRY=10_PASS_0_FAIL_0_SKIP` (`junit-d55-a06-entry-verified.xml`, blob `3727860f3c5cfe4c99fc5e58401c3a61df738716`)
  - `D55_A5_AMENDMENT=10_PASS_0_FAIL_0_SKIP` (`junit-d55-a5-amendment-verified.xml`, blob `78b58fb4f64abc5c5402fcbe06a36a33b55ed3d6`)
  - `D55_M3E_FULL_SUITE=23_PASS_0_FAIL_0_SKIP` (`junit-d55-m3e-full-suite-verified.xml`, blob `2a0cbad7330c5f5b4ac322ea69c38b6f2df4345a`)
  - `D55_P5_COMBINED=43_PASS_0_FAIL_0_SKIP` (`junit-d55-p5-obligations-verified.xml`, blob `19ad533ebc170956286d87b8841bb88da07f0208`)
  - `D55_DISTINCT_JUNIT_NODE_IDENTITIES=53` across the 4 overlapping receipts (`P5_SHARED_OBLIGATIONS=6_OF_6_ACCEPTED_BOUNDED`, `A5_EXACT_PIN_AMENDMENT=ACCEPTED_BOUNDED`, `M3E_ADDITIVE_SCHEMA_AMENDMENT=ACCEPTED_BOUNDED`).
- **Historical Reports Preserved Unchanged:** `123_D54B_OBLIGATION_MAP_AND_REAL_SESSION_LOSS.md`, `126_D54E_HIST382_RECONCILIATION_AND_FINAL_CLOSURE_SUMMARY.md`, `127_D55_CONTROL_LEDGER_ADJUDICATION_AND_OWNER_SCOPE.md`, `128_D55_A5_M3E_P5_CLOSURE_AND_FINAL_CP03_CANDIDATE.md`, all JUnit XML receipts, all production files (`services/persistence.py` `2a8e6fbb...`, `services/pump_simulation.py` `6c25f05b...` / SHA-256 `483db59a...`), and all test files (`tests/test_f04_reuse_predicates.py` `50c90b92...`, `tests/test_m3_e_vent_cp03cb_review.py` `97970257...`) are preserved byte-for-byte unchanged.

## 2. Control Semantic Reconciliation (`F04_D56_CONTROL_SEMANTIC_RECONCILIATION_01` — Sections 4–5)
### 2.1 Source-Equivalence Proof (`96a46a47` -> `6aa76ac0`)
`git diff --name-status 96a46a470f3f99ed827c55e71626fe17a9b566c4..6aa76ac067d43dc5d85ad347c25b514bd3164971` touches **ONLY 13 paths**: `11` additive files under `docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/` (`126_D54E`, `127_D55`, `128_D55`, 4 D54-E clean-source/frozen-F01 JUnit XMLs, 4 D55 JUnit XMLs) and `2` D55 test files (`tests/test_f04_reuse_predicates.py`, `tests/test_m3_e_vent_cp03cb_review.py`). **Zero production source files** and **zero of the 28 ledger test files (`28/28` byte-identical)** changed between `96a46a47` and `6aa76ac0`. Therefore existing D50–D54 passing JUnit evidence from `96a46a47` and D54-B/D54-C/D52-BC receipts remains strictly source-equivalent for all 75 controls, with **0** missing mandatory predicates and **0** controls requiring re-execution.

### 2.2 Explicit Summary of Report `127_D55` Semantic Drift Corrections (`OWN-R02..OWN-R15` & `Q04–Q09`)
Report `127_D55` is preserved unchanged; the following semantic/index drifts in `127_D55` are reconciled directly against exact D56 Section 4 definitions and verified `test_f04_d52_durable_coupled_recovery.py` (`fc3119dd7e39f46f4a524f84ffb79b60f0d69fd7`) & companion test assertions:

| Control ID | Exact D56 Controlling Requirement | `127_D55` Drift Corrected | Causal Existing Evidence Summary |
|---|---|---|---|
| `SUP04` | Queued effecting work must cancel safely, without deferred invocation after refusal. | NONE (verified aligned) | test_f04_d40_network_owner.py:71-88 asserts owner.call raises LifecycleStopped('refused') on close(timeout=0.01) and client.published is never set; test_f04_d41_owner_rendezvous.py:80-86 & 64-77 assert owner.close() cancels ready reservation before slot.call with LifecycleStopped('cancelled') and refusal never appends 'publish'. |
| `SUP07` | A timeout or unresponsive sender must not be treated as confirmed process death. | NONE (verified aligned) | test_f04_d43_supervised_prototype.py:27-28 (`wait_death(0.01) is None`, `close()` raises `SupervisionRefused`); test_f04_d44_supervised_gateway.py (`wait_death(0.25) is None and not death_confirmed`); test_f03_d50_review_boundary.py (live/unterminated sender refused); test_f04_d52_durable_coupled_recovery.py:594-638 sub-case `(g)` (`RecoveryRefused(match='not confirmed terminated')`); test_f04_d41_owner_rendezvous.py:168-195 (`termination_proven=False`, `LifecycleStopped('deadline')`). |
| `SUP14` | Authorized disposable recovery must precede otherwise prohibited interrupted ownership readmission. | NONE (verified aligned) | test_f04_d43_supervised_prototype.py:47-48 (`admit_owned` raises `OwnershipRecordError` after confirmed kill); test_f04_d52_durable_coupled_recovery.py:259-265 & 380-405 (`admit_owned` and `f02_database.reopen` refuse before `execute_coupled_recovery`, succeed only after authorized reviewed coupled recovery); test_f04_d54_real_session_loss.py:416-451. |
| `SHT06` | Reconnect and shutdown must preserve the bounded sender lifecycle and prevent unauthorized continuation. | NONE (verified aligned) | Connect guard tests fence concurrent/repeated connect and close; network owner cancels pending work on close; `test_f04_d54_real_session_loss.py` proves on real Mosquitto 2.0.23 restart & session eviction that `CONNACK(session_present=False)` refuses unsafe continuation and conserves commands (no synthetic callback treated as broker proof). |
| `Q04` | Same legitimate client and applicable continuing session for retransmission. | NONE (verified aligned) | Wrapper trace: `test_q01`[0..9], `test_q02`[0..9], `test_q03`[0..5] -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L464-475 (`transport._network_owner.resume_reconnect()`, `assert reconnected.wait(8) and transport.session_present`, same client instance & client_id). |
| `Q05` | Same exact MID and canonical payload. | NONE (verified aligned) | Wrapper trace: all 26 `Q01-Q03` nodes -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L479-510 (raw TLS wire decoder `wire_publishes` asserts `len(captured)==2`, identical `mid == packets[0][0]`, `matches_application_payload`, `packets[0][:4]==packets[1][:4]`, `not captured[0]['dup'] and captured[1]['dup'] is True`). |
| `Q06` | Zero additional application resend. | NONE (verified aligned) | Wrapper trace: all 26 `Q01-Q03` nodes -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L478 & L519 (`assert len(app_publishes)==1 and len(packets)==2`; second `gw.dispatch_claimed` asserts `refused['wire']=='not_attempted' and len(app_publishes)==1`). |
| `Q07` | Exactly one simulated STOP effect. | NONE (verified aligned) | Wrapper trace: all 26 `Q01-Q03` nodes -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L476-477 & L526 (`duplicate_execution['duplicate'] is True`, identical `ack`/`result`, `SELECT count(*) FROM device_commands WHERE intent='stop'` == `1`). |
| `Q08` | Exactly one durable confirmation. | NONE (verified aligned) | Wrapper trace: all 26 `Q01-Q03` nodes -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L927, L936-937, L943-944 (`domain_reconciliation=='measurement_confirmed'`, replay returns `outcome=='duplicate'` & `domain_reconciled is False`, owner `status=='confirmed'`, single `pump_simulation_events WHERE event_type='confirm'`). |
| `Q09` | Exact authenticated 140 mL accounting in the specified historical scenario. | NONE (verified aligned) | Wrapper trace: all 26 `Q01-Q03` nodes -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L938, L954, L962, L985 (authenticated sensor measurement `7s * 1200 mL/min = 140 mL`, `delivered_today_ml == 140.0`, distinct from reservation, conserved across replay and conflicting-evidence attempts). |
| `OWN-R02` | Confirmed actual process termination. | CORRECTED FROM 127_D55: Report 127 had mislabeled OWN-R02 as multi-store exclusion (which is OWN-R11); rebound directly to confirmed-termination assertions. | test_f04_d52_durable_coupled_recovery.py:594-638 sub-case `(g)` starts live supervised GatewayProcess (`l_bind.start()`, `wait_for('BROKER_SUBSCRIPTIONS_READY', 20)`) and asserts `execute_coupled_recovery(l_bind, valid_token)` raises `RecoveryRefused(match='not confirmed terminated')`; L207 `_setup_interrupted_world` enforces `process.kill_and_wait(5) < 0 and process.death_confirmed`; test_f03_d50_review_boundary.py proves launch binding refuses unterminated processes. |
| `OWN-R03` | Review of populated persisted stores. | REFINED FROM 127_D55: Aligned verbatim to D56 'Review of populated persisted stores' with full D50/D52/D42 evidence set. | test_f04_d50_actual_review.py populates real F02/F03/Owner/Device SQLite stores (both `CONSISTENT_UNRESOLVED` and `CONSISTENT_CONFIRMED`) and executes read-only `excl.review_coupled(binding)` verifying `eligible_for_authorization is True` without DB mutation; test_f03_d50_review_boundary.py verifies canonical DB review reads bytes without mutation; test_f04_d52_durable_coupled_recovery.py:302-314 reviews populated interrupted stores before recovery. |
| `OWN-R04` | Conservation of pending and possibly sent attempts and reservations. | CORRECTED FROM 127_D55: Report 127 had mislabeled OWN-R04 as factory-to-store binding (part of OWN-R05); rebound to outbox attempt/reservation conservation. | test_f04_d52_durable_coupled_recovery.py:283-290 verifies unresolved `f03_command_outbox` row `state == 'CLAIMED'`, `reserved_at_utc is not None`, `sent_at_utc is None`; L368-371, L410-415 & L455-465 prove `_snapshot_sqlite_safe(f03_path) == before_f03`, `('CLAIMED', None)` survives ordinary reopen and replacement restart; all 7 SIGKILL boundaries prove `_snapshot_sqlite_safe(f03_path) == before_f03`. |
| `OWN-R05` | Cross-store causal provenance. | REFINED FROM 127_D55: Expanded wrong/spoofed parameterized IDs and added D51 factory-to-store provenance bindings. | D50 negative controls reject wrong/spoofed factory stores, broken command/receipt/owner cross-store provenance, malformed external artifact manifests, and aliased owner stores; `test_d52_positive_coupled_recovery_restart_and_audit_chain` L333-366 & L496-505 verify F02/F03 provenance links (`journal_tail_sha256 == entry_sha256`, `previous_sha256` audit chain). |
| `OWN-R06` | Exact accounting conservation. | CORRECTED FROM 127_D55: Report 127 had mislabeled OWN-R06 as Ed25519 signature verification (which is OWN-R08); rebound directly to exact accounting conservation. | test_f04_d52_durable_coupled_recovery.py:292-314, 368-371, 464-465 verify `reservation_ml == 150.0`, `exact_accounting_review['verified'] is True`, and `_snapshot_sqlite_safe(owner_path) == before_owner` across recovery & restart; `test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint` preserves `140.0 mL` confirmed accounting across WAL checkpoint recovery; `test_f04_d50_actual_review.py` verifies exact `Fraction` accounting and rejects corrupted accounting. |
| `OWN-R07` | Missing recovery authority refused. | CORRECTED FROM 127_D55: Report 127 had mislabeled OWN-R07 as pre-intent expiration (which is OWN-R12); rebound directly to missing recovery authority refusal. | test_f04_d52_durable_coupled_recovery.py:525-530 sub-case `(a)` asserts `execute_coupled_recovery(binding, None)` and `execute_coupled_recovery(binding, {})` raise `RecoveryRefused` with `not journal_path.exists()`; `test_invalid_review_permission_is_refused_without_consuming_token[missing]` & `[malformed]` refuse missing/malformed permission without consuming token; `test_execute_coupled_recovery_rejects_untrusted_inputs` rejects missing/untrusted inputs. |
| `OWN-R08` | Forged recovery authority refused. | CORRECTED FROM 127_D55: Report 127 had mislabeled OWN-R08 as live-sender refusal (which is OWN-R02); rebound directly to forged/wrong-authority refusal. | test_f04_d52_durable_coupled_recovery.py:532-544 sub-cases `(b)` forged signature (`'A' * len`) & `(c)` wrong Ed25519 keypair raise `RecoveryRefused` with `not journal_path.exists()`; all 3 `test_invalid_review_key_refused[...]` nodes + `[forged]`/`[wrong_key]` in `test_f04_d42_test_authorization.py` reject forged/untrusted keys without consuming tokens. |
| `OWN-R09` | Wrong assignment or changed reviewed state refused. | NONE (verified aligned) | test_f04_d52_durable_coupled_recovery.py:578-592 sub-case `(f)` wrong assignment (`execute_coupled_recovery(w_other['binding'], valid_token)` raises `RecoveryRefused(match='review_sha256|authority')`) and L716-727 sub-case `(j)` post-review `pump_simulation_operations.updated_at` mutation raises `RecoveryRefused(match='fresh review or authority')`, `not journal.exists()`; `[wrong_packet]`, `test_changed_source_on_final_recheck...`, and `test_state_token_changes...` reinforce. |
| `OWN-R10` | Authorization replay refused. | NONE (verified aligned) | test_f04_d52_durable_coupled_recovery.py:373-376 (immediate replay raises `RecoveryRefused(match='already consumed')`), L488-490 (cross-interruption replay on `binding2` raises `RecoveryRefused(match='already consumed')`), L836-837 (replay after `[after_completion-True]` SIGKILL boundary refused); `test_f04_d42_test_authorization.py` proves one-use across restart and concurrent single-winner consumption. |
| `OWN-R11` | Recovery and writer exclusion. | NONE (verified aligned) | test_f04_d52_durable_coupled_recovery.py:640-737 sub-cases `(h)` external device SQLite writer blocks recovery (`RecoveryRefused(match='device store exclusion|locked')`) & `(i)` mid-commit `_stage_hook=probe_concurrent_writers` proves all 5 OS subprocesses (device writer, owner writer, direct F02 `GreenhouseStore`, rival F03 `ownership_lock`, rival F02 `ManagedSimulation`) exit `rc == 1` while recovery completes cleanly; plus D45/D47/D48 exclusion controls. |
| `OWN-R12` | Stale authorization refused. | CORRECTED FROM 127_D55: Report 127 had mislabeled OWN-R12 as peer admission guards (part of OWN-R13); rebound directly to stale/expired authorization refusal. | test_f04_d52_durable_coupled_recovery.py:546-576 sub-cases `(d)` already-expired token raises `RecoveryRefused(match='expired')` and `(e)` borderline token valid at signature check (Call 1) but expired before Step 7 durable intent (Call 2) raises `RecoveryRefused(match='expired before durable recovery intent')` with zero journal or peer guards written; `test_f04_d42_test_authorization.py` `[expired]` & `[future]` also refuse without consuming tokens. |
| `OWN-R13` | Interrupted recovery fails closed. | REFINED FROM 127_D55: Expanded all 7 SIGKILL boundaries + all 12 coupled guard cases + all 11 admission guard nodes explicitly. | All 7 exact `test_d52_sigkill_interruption_at_durable_boundary` boundaries (`os.fork()` + `os.kill(SIGKILL)`) prove all 6 incomplete boundaries (`after_intent`, `after_f03_guard`, `after_both_guards`, `after_f02_baseline`, `after_f03_baseline`, `before_final_completion`) fail closed (`ProvisioningError`, `OwnershipRecordError`, `RecoveryRefused`) while conserving all 4 SQLite stores; all 12 `test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings` cases and all 11 `test_f03_d45_recovery_admission.py` nodes fail closed on incomplete/missing/symlink/public/contradictory recovery artifacts. |
| `OWN-R14` | Explicitly authorized disposable recovery. | CORRECTED FROM 127_D55: Report 127 had narrowed OWN-R14 to WAL checkpoint only; aligned to D56 'Explicitly authorized disposable recovery' + WAL checkpointing. | test_f04_d52_durable_coupled_recovery.py:311-367 requires explicit external Ed25519 authorization over reviewed state (read-only verifier stays non-consuming), records `rec_f02['managed_runtime']['state']=='recovered'` & `rec_f03['provenance']=='reviewed_coupled_recovery'` with `0o600` journal & peer guards, and chains a 2nd explicit recovery; `test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint` executes explicit reviewed recovery + D48 WAL checkpointing; `test_signed_real_disposable_packet_does_not_authorize_takeover` proves disposable packet alone cannot authorize takeover. |
| `OWN-R15` | Ordinary restart and exactly-once business-effect conservation. | REFINED FROM 127_D55: Explicitly enforces causal proof of exactly-once business-effect conservation across all 4 stores and passive wire observer (not merely ledger-row counting). | test_f04_d52_durable_coupled_recovery.py:378-469 & 507-510 verifies ordinary `f02_database.reopen` + `ManagedSimulation` + `admit_owned` succeed cleanly, live Mosquitto 2.0.23 replacement gateway (`d52-supervised-replacement-1`, `clean_start=True`) runs 100 cycles with passive downlink observer proving `downlink_frames == []` (zero automatic resend), non-meta F03 tables conserved, and owner & device DB snapshots byte/row-identical (zero duplicate business effect); `test_coupled_recovered_state_admits_both_orders_and_preserves_audit_history` admits both F02->F03 & F03->F02 reopen orders; `test_f04_d54_real_session_loss.py` proves separated replacement restart after real broker restart. |

### 2.3 Complete Audited 75/75 Reconciled Control Ledger (All 7 Required Fields Per Row, Zero Shorthand)
All 75 rows (`15 SUP + 10 H + 12 SHT + 10 W + 12 Q + 16 OWN-R`) are **`CLOSED`** (`0 OPEN`) and serialized in machine-readable form in `129_D56_CONTROL_LEDGER_AND_INVENTORY.json`. Every cited node ID below was programmatically verified `PASS` (`0 fail / 0 error / 0 skip`) inside the exact JUnit XML blob(s) listed:

#### `SUP01` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103): F03 owner-exclusion boundary on live assignment.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d42_disposable_review.py::test_live_same_process_f03_owner_excludes_second_admission_and_review`; `tests/test_f04_d43_supervised_prototype.py::test_containment_and_f03_ownership_live_and_clean_exit`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts live F03 ownership holds exclusive lock and refuses concurrent second admit_owned/review with SnapshotRejected('ownership already held').
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP02` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103): Exclusive F03 assignment ownership across supervised gateway lifecycle.
2. **Exact Test File(s) & Full Expanded Node ID(s) (3):** `tests/test_f04_d44_supervised_gateway.py::test_actual_gateway_broker_start_and_command_under_containment[False]`; `tests/test_f04_d44_supervised_gateway.py::test_actual_gateway_broker_start_and_command_under_containment[True]`; `tests/test_f04_d43_sender_fence.py::test_real_gateway_sender_owner_close_and_second_transport_are_fenced`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts supervised GatewayProcess acquires exclusive F03 ownership under seccomp containment and fences competing transports across clean/stalled runs.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP03` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (104): Assignment-bound sender capability/fence excluding unbound transports & diagnostic identities from effecting publications.
2. **Exact Test File(s) & Full Expanded Node ID(s) (3):** `tests/test_f04_d43_sender_fence.py::test_real_independent_transport_cannot_publish_command_or_disguised_downlink`; `tests/test_f04_d45_alternative_sender.py::test_broker_gateway_refuses_alternative_network_adapter_before_publish`; `tests/test_f04_d45_diagnostic_acl.py::test_diagnostic_identity_isolated_by_actual_broker_acl`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts unbound transports, alternative network adapters, and diagnostic MQTT identities are refused before publish or isolated by Mosquitto ACL.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP04` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Queued effecting work must cancel safely, without deferred invocation after refusal.
   - *Historical/Pre-adjudication Note:* Pre-D55 123_D54B had provisionally pointed to diagnostic ACL/alt sender; D55/D56 corrected directly to queued-work cancellation controls.
2. **Exact Test File(s) & Full Expanded Node ID(s) (3):** `tests/test_f04_d40_network_owner.py::test_close_refuses_hung_network_and_pending_call_never_runs`; `tests/test_f04_d41_owner_rendezvous.py::test_close_cancels_ready_reservation_before_start`; `tests/test_f04_d41_owner_rendezvous.py::test_reservation_refusal_never_invokes_publish_and_sqlite_stays_caller_owned`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d40_network_owner.py:71-88 asserts owner.call raises LifecycleStopped('refused') on close(timeout=0.01) and client.published is never set; test_f04_d41_owner_rendezvous.py:80-86 & 64-77 assert owner.close() cancels ready reservation before slot.call with LifecycleStopped('cancelled') and refusal never appends 'publish'.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP05` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103): Whole-gateway process supervision preventing rival active senders.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d44_supervised_gateway.py::test_actual_gateway_broker_start_and_command_under_containment[True]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_negative_controls_expiration_and_concurrent_writer_exclusion`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts active supervised GatewayProcess prevents rival active sender admission and recovery exclusion blocks concurrent rival writers.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP06` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103): Bounded direct-child shutdown/wait timeout reporting without falsely claiming death.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d43_supervised_prototype.py::test_containment_and_f03_ownership_live_and_clean_exit`; `tests/test_f04_d44_supervised_gateway.py::test_actual_gateway_broker_start_and_command_under_containment[True]`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d43_supervised_prototype.py:27-28 asserts wait_death(0.01) is None and close() raises SupervisionRefused; test_f04_d44_supervised_gateway.py asserts wait_death(0.25) is None and not death_confirmed.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP07` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** A timeout or unresponsive sender must not be treated as confirmed process death.
2. **Exact Test File(s) & Full Expanded Node ID(s) (5):** `tests/test_f04_d43_supervised_prototype.py::test_containment_and_f03_ownership_live_and_clean_exit`; `tests/test_f04_d44_supervised_gateway.py::test_actual_gateway_broker_start_and_command_under_containment[True]`; `tests/test_f03_d50_review_boundary.py::test_launch_binding_requires_actual_supervised_termination`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_negative_controls_expiration_and_concurrent_writer_exclusion`; `tests/test_f04_d41_owner_rendezvous.py::test_active_publication_close_reports_deadline_without_falsely_cancelling`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d43_supervised_prototype.py:27-28 (`wait_death(0.01) is None`, `close()` raises `SupervisionRefused`); test_f04_d44_supervised_gateway.py (`wait_death(0.25) is None and not death_confirmed`); test_f03_d50_review_boundary.py (live/unterminated sender refused); test_f04_d52_durable_coupled_recovery.py:594-638 sub-case `(g)` (`RecoveryRefused(match='not confirmed terminated')`); test_f04_d41_owner_rendezvous.py:168-195 (`termination_proven=False`, `LifecycleStopped('deadline')`).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP08` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103): OS-confirmed child termination (pidfd + SIGKILL + wait/reap) before any post-death step.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d43_supervised_prototype.py::test_confirmed_kill_does_not_authorize_active_assignment`; `tests/test_f03_d50_review_boundary.py::test_launch_binding_requires_actual_supervised_termination`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts `kill_and_wait(5) < 0 and death_confirmed` is strictly required before launch-binding / post-death review.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP09` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103): Durable preservation of reserved CLAIMED/null-sent outbox row across abrupt child death.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d42_disposable_review.py::test_populated_possible_send_survives_supervised_child_death_and_review`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_replacement_session_ownership_separation_and_d52_conservation`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts `f03_command_outbox` row remains `('CLAIMED', None)` across SIGKILL of GatewayProcess and is durably preserved for review.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP10` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103): Ordinary F03/F02 admission refusal after unclean child termination.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d43_supervised_prototype.py::test_confirmed_kill_does_not_authorize_active_assignment`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_replacement_session_ownership_separation_and_d52_conservation`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts `admit_owned(assignment)` raises `OwnershipRecordError` and `f02_database.reopen` raises `ProvisioningError` after unclean SIGKILL.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP11` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103): Clean replacement separation after confirmed death and reviewed recovery, with zero automatic resend.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_replacement_session_ownership_separation_and_d52_conservation`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts replacement GatewayProcess uses distinct client_id + clean_start=True and passive MQTT downlink observer records `downlink_frames == []`.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP12` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103, 121): Positive uncontained fork() flock-retention discriminator vs Linux x86-64 seccomp containment preventing descendants.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_sup12_uncontained_fork_retains_flock_while_seccomp_prevents_descendants`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts uncontained `fork()` retains parent flock while seccomp-contained GatewayProcess refuses child creation.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP13` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103, 121): Strict supervised startup readiness ordering (CONTAINMENT_ESTABLISHED -> F03_ADMITTED -> GATEWAY_INITIALIZED -> BROKER_SUBSCRIPTIONS_READY) and invalid config refusal.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_sup13_readiness_ordering_and_invalid_supervised_configs_refused`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts exact 4-stage startup observation sequence and fail-closed refusal of invalid supervised gateway configurations.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP14` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Authorized disposable recovery must precede otherwise prohibited interrupted ownership readmission.
   - *Historical/Pre-adjudication Note:* Pre-D55 123_D54B provisional mapping corrected directly to pre-recovery refusal + authorized recovery before ordinary readmission.
2. **Exact Test File(s) & Full Expanded Node ID(s) (3):** `tests/test_f04_d43_supervised_prototype.py::test_confirmed_kill_does_not_authorize_active_assignment`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_replacement_session_ownership_separation_and_d52_conservation`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d43_supervised_prototype.py:47-48 (`admit_owned` raises `OwnershipRecordError` after confirmed kill); test_f04_d52_durable_coupled_recovery.py:259-265 & 380-405 (`admit_owned` and `f02_database.reopen` refuse before `execute_coupled_recovery`, succeed only after authorized reviewed coupled recovery); test_f04_d54_real_session_loss.py:416-451.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SUP15` (`SUP`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (104, 121): Causal sender-fence bypass mutation discriminator proving fence is causally enforcing against rival broker publish.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_sup15_causal_sender_fence_bypass_mutation_allows_rival_broker_publish`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts rival transport raises `TransportUnavailable` when fenced (`rival.sent == ()`), and publishes to Mosquitto only when `f04_sender_fence.authorize` is test-bypassed.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `H01` (`H`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Publication reservation precedes caller authority observation and excludes concurrent network jobs.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d41_owner_rendezvous.py::test_reservation_waits_before_caller_authority_and_excludes_other_network_jobs`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts `reserve_publication()` enters exclusive slot before caller authority check and blocks other network jobs during slot.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `H02` (`H`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Revocation while reservation pending observed before publication and refuses send.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d41_owner_rendezvous.py::test_revocation_while_reservation_pending_is_seen_before_publication`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts authority revocation occurring while reservation waits is observed before slot publish and prevents send.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `H03` (`H`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101, 121): Real-broker STOP handoff lease ordering (reservation before authority check, publish inside exclusive handoff, PUBACK wait after release).
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_h03_real_broker_stop_handoff_lease_ordering`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts exact lease-order probe sequence around real Mosquitto STOP dispatch (`ordering_probe=True`).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `H04` (`H`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Queued command whose absolute expiry elapses before wire publication is refused and never published.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d40_network_owner.py::test_queued_command_must_not_publish_after_absolute_expiry`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts queued dispatch whose absolute expiry elapses before network execution raises expiry refusal without calling `publish()`.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `H05` (`H`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101, 121): Real-broker STOP clock regression / expiry violation refused before publish.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_h05_real_broker_stop_clock_regression_refused_before_publish`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts `stop_verdict['wire'] == 'not_attempted'`, `retry_eligible is False`, `pump_stop_publication_consumptions == 0`, pump stays `'running'`.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `H06` (`H`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101, 121): Real-broker STOP authority change (credential revoked or stale binding) refused before publish.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d53_supervised_sender_qualification.py::test_h06_real_broker_stop_authority_change_refused_before_publish[revoke]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_h06_real_broker_stop_authority_change_refused_before_publish[stale]`
3. **Exact Assertion(s) / Causal Subcase(s):** Both `[revoke]` and `[stale]` variants assert `wire == 'not_attempted'`, `retry_eligible is False`, zero STOP consumptions, and device stays `'running'`.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `H07` (`H`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): SQLite authority checks remain strictly caller-thread owned.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d41_owner_rendezvous.py::test_reservation_refusal_never_invokes_publish_and_sqlite_stays_caller_owned`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts caller-owned SQLite connection executes authority check on caller thread inside `reserve_publication()` without touching network thread.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `H08` (`H`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101, 121): Concurrent dispatches serialize cleanly through exclusive rendezvous without overlapping publish/loop.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_h08_h10_concurrent_dispatch_serialization_and_causal_expiry_mutation`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts overlapping concurrent dispatch on same Gateway is serialized/rejected cleanly by `_active_outbox_adapter`.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `H09` (`H`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Pre-publish refusal under handoff never invokes Paho publish().
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d41_owner_rendezvous.py::test_reservation_refusal_never_invokes_publish_and_sqlite_stays_caller_owned`; `tests/test_f04_d53_supervised_sender_qualification.py::test_sec5_all_five_durable_delivery_states_and_zero_auto_resend`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts refused reservation never calls `slot.call(publish)` and refused/uncertain states never emit automatic resend.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `H10` (`H`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101, 121): Causal expiry-refresh mutation proves wire-boundary absolute-expiry refresh is causally required.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_h08_h10_concurrent_dispatch_serialization_and_causal_expiry_mutation`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts mutating wire-boundary absolute expiry check causes detectable expiry bypass, proving causal necessity of refresh.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT01` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Queued / ready-before-start reservation cancelled cleanly on close() and never executes.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d41_owner_rendezvous.py::test_close_cancels_ready_reservation_before_start`; `tests/test_f04_d40_network_owner.py::test_close_refuses_hung_network_and_pending_call_never_runs`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts `owner.close()` cancels ready reservation with `LifecycleStopped('cancelled')` and `calls == []` / `not client.published.is_set()`.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT02` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Bounded close() reporting when active publication blocks, without falsely claiming cancellation.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d41_owner_rendezvous.py::test_active_publication_close_reports_deadline_without_falsely_cancelling`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts `owner.close(timeout=0.03)` raises `LifecycleStopped('deadline')` in `<1s` while `thread.is_alive()` and `termination_proven=False`.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT03` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (106): Repeated/concurrent connect() refused without leaking a second network owner.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d42_candidate_connect_guard.py::test_real_broker_repeated_connect_refused_without_leaking_owner`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts repeated `connect()` on live Mosquitto raises refusal and leaves exactly one network owner.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT04` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Lost-PUBACK / interruption uncertainty fails closed as POSSIBLY_SENT / UNKNOWN_AFTER_INTERRUPTION.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d53_supervised_sender_qualification.py::test_sec5_all_five_durable_delivery_states_and_zero_auto_resend`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_session_eviction_loss_fails_closed_and_conserves_command`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts all 5 durable delivery states (`NOT_SENT`, `ACKNOWLEDGED`, `POSSIBLY_SENT`, `UNKNOWN_AFTER_INTERRUPTION`, `REFUSED_PRE_PUBLISH`) and zero automatic resend on real eviction loss.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT05` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (106): close() racing with in-progress connect() fences completion without leaking a second owner.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d42_candidate_connect_guard.py::test_close_during_connect_fences_completion_without_second_owner`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts racing `close()` during `connect()` fences connect completion with zero leaked owner threads.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT06` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Reconnect and shutdown must preserve the bounded sender lifecycle and prevent unauthorized continuation.
2. **Exact Test File(s) & Full Expanded Node ID(s) (5):** `tests/test_f04_d42_candidate_connect_guard.py::test_close_during_connect_fences_completion_without_second_owner`; `tests/test_f04_d42_candidate_connect_guard.py::test_real_broker_repeated_connect_refused_without_leaking_owner`; `tests/test_f04_d40_network_owner.py::test_close_refuses_hung_network_and_pending_call_never_runs`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_session_loss_refuses_unsafe_continuation`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_session_eviction_loss_fails_closed_and_conserves_command`
3. **Exact Assertion(s) / Causal Subcase(s):** Connect guard tests fence concurrent/repeated connect and close; network owner cancels pending work on close; `test_f04_d54_real_session_loss.py` proves on real Mosquitto 2.0.23 restart & session eviction that `CONNACK(session_present=False)` refuses unsafe continuation and conserves commands (no synthetic callback treated as broker proof).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT07` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (106, 121): Old / stale Paho client callbacks retired on close() and cannot complete current waiters.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d53_supervised_sender_qualification.py::test_sec6_sht07_sht08_old_callback_retirement_and_close_wakes_puback_waiter`; `tests/test_f04_d42_candidate_connect_guard.py::test_stale_client_publish_callback_cannot_complete_current_waiter`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts stale client callbacks from retired connection generations are ignored and cannot satisfy active waiters.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT08` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (121): close() wakes blocked PUBACK waiters with fail-closed indeterminate error rather than hanging.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_sec6_sht07_sht08_old_callback_retirement_and_close_wakes_puback_waiter`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts closing transport wakes blocked PUBACK waiter with fail-closed indeterminate outcome rather than hanging.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT09` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (108, 121): F03 owner lifetime interlock refuses owner close while transport is bound until exact consumer release.
2. **Exact Test File(s) & Full Expanded Node ID(s) (3):** `tests/test_f03_d44_owner_interlock.py::test_owner_close_refuses_bound_consumer_until_exact_release`; `tests/test_f03_d44_owner_interlock.py::test_close_and_bind_race_does_not_allow_both`; `tests/test_f04_d53_supervised_sender_qualification.py::test_sht09_sht10_lifetime_interlock_and_inherited_transport_fork_refusal`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts `owner.close()` refuses while bound consumer holds transport and succeeds only after exact consumer release.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT10` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (108, 121): Inherited F03 owner handle or inherited MqttTransport across fork() refuses admission/binding/dispatch/close.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f03_d44_owner_interlock.py::test_inherited_handle_cannot_admit_bind_or_close`; `tests/test_f04_d53_supervised_sender_qualification.py::test_sht09_sht10_lifetime_interlock_and_inherited_transport_fork_refusal`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts `os.fork()` child receives `TransportUnavailable('inherited transport')` on `release_after_closed` and cannot admit/bind/close parent handles.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT11` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Reentrant network-owner call refused immediately without deadlock.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d40_network_owner.py::test_reentrant_owner_call_is_refused_without_deadlock`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts invoking `owner.call(...)` from inside the owner thread raises reentrant refusal immediately.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `SHT12` (`SHT`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Real MQTT broker interruption maps to POSSIBLY_SENT / TransportUnavailable, never clean refusal.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_mqtt_reconnect.py::test_R7_a_broker_killed_mid_dispatch_is_interruption_not_refusal`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_session_loss_refuses_unsafe_continuation`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts killed Mosquitto mid-dispatch records `POSSIBLY_SENT` / interruption rather than clean pre-publish refusal.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-hist-half1-verified.xml` (blob `79dd977d809c1252bd7922ab8e2ee760361f6b44`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `W01` (`W`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Real-broker concurrent subscriptions individually acknowledged by distinct MID.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d41_owner_rendezvous.py::test_real_broker_concurrent_subscriptions_are_individually_acknowledged`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts concurrent subscriptions against live Mosquitto receive distinct MIDs and individual SUBACKs.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `W02` (`W`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Distinct concurrent SUBACK success vs broker refusal strictly correlated to their own MIDs.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d41_owner_rendezvous.py::test_distinct_concurrent_subacks_keep_success_and_refusal_correlated`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts concurrent SUBACK grant and refusal remain strictly correlated by MID without cross-talk.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `W03` (`W`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Timed-out SUBACK MID retired; reused MID never attributed to a new subscription.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d41_owner_rendezvous.py::test_timed_out_suback_and_reused_mid_are_never_attributed_to_new_call`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts late SUBACK on a retired MID cannot satisfy a later subscription reusing the MID.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `W04` (`W`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101, D54 Sec 4): Real-broker reconnect continuity (session_present=True) vs actual broker-lost session (CONNACK session_present=False via real Mosquitto 2.0.23 eviction & restart) failing closed, conserving commands, refusing unsafe continuation, blocking stale QoS 1 resend.
2. **Exact Test File(s) & Full Expanded Node ID(s) (4):** `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_session_eviction_loss_fails_closed_and_conserves_command`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_session_loss_refuses_unsafe_continuation`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_replacement_session_ownership_separation_and_d52_conservation`; `tests/test_f04_d53_supervised_sender_qualification.py::test_sec6_w04_live_reconnect_session_continuity_and_session_loss_fail_closed`
3. **Exact Assertion(s) / Causal Subcase(s):** Real Mosquitto 2.0.23 eviction (`clean_start=True`) and broker restart (`empty session store`) prove `CONNACK(session_present=False)` fails closed, blocks stale QoS1 resend, conserves commands, and requires D52 recovery + separated replacement session; live continuity leg of `test_sec6_w04` proves `session_present=True` continuity (no synthetic callback relied upon for broker session-loss).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `W05` (`W`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (112, 115): Full MID exhaustion and shared 65535 publication/subscription packet-ID budget fail closed before network invocation.
2. **Exact Test File(s) & Full Expanded Node ID(s) (10):** `tests/test_f04_d47_mid_exhaustion.py::test_all_publication_mids_retired_refuses_before_publish`; `tests/test_f04_d47_mid_exhaustion.py::test_all_subscription_mids_retired_refuses_before_subscribe`; `tests/test_f04_d47_mid_exhaustion.py::test_last_unretired_publication_mid_still_completes`; `tests/test_f04_d47_mid_exhaustion.py::test_last_unretired_subscription_mid_still_completes`; `tests/test_f04_d48_mid_budget.py::test_failed_subscribe_still_charges_shared_budget`; `tests/test_f04_d48_mid_budget.py::test_failure_still_consumes_budget_and_cannot_be_reset_by_reconnect`; `tests/test_f04_d48_mid_budget.py::test_public_pinned_paho_packet_ids_wrap_after_65535_even_on_queue_failure`; `tests/test_f04_d48_mid_budget.py::test_real_paho_public_calls_share_ids_across_reconnect`; `tests/test_f04_d48_mid_budget.py::test_shared_budget_counts_a_subscribe_before_refusing_publish`; `tests/test_f04_d48_mid_budget.py::test_wrong_paho_source_refused_before_network`
3. **Exact Assertion(s) / Causal Subcase(s):** All 4 `test_f04_d47_mid_exhaustion.py` nodes + all 6 `test_f04_d48_mid_budget.py` nodes verify 65535 shared pub/sub MID budget, wrap behavior, failure charging, and pinned Paho source enforcement.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `W06` (`W`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (112, 121): Partial MID reuse / shared budget across publish & subscribe fails closed without claiming cancellation.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_sec5_w06_w07_w08_partial_mid_reuse_and_concurrent_late_puback_suback`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts partial MID reuse across publish/subscribe fails closed without falsely claiming cancellation.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `W07` (`W`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (121): Concurrent late PUBACK/SUBACK on retired MID never completes an active waiter.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_sec5_w06_w07_w08_partial_mid_reuse_and_concurrent_late_puback_suback`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts late PUBACK/SUBACK matching a retired MID is ignored and cannot complete a concurrent active waiter.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `W08` (`W`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101, 121): Timed-out PUBACK MID reuse cannot falsely acknowledge a new publication.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d41_owner_rendezvous.py::test_timed_out_puback_mid_reuse_cannot_ack_a_new_publication`; `tests/test_f04_d53_supervised_sender_qualification.py::test_sec5_w06_w07_w08_partial_mid_reuse_and_concurrent_late_puback_suback`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts late PUBACK from timed-out publication cannot acknowledge a new publication reusing the same MID.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `W09` (`W`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Disconnect wakes pending subscription waiters cleanly without claiming SUBACK.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d41_owner_rendezvous.py::test_disconnect_wakes_pending_subscription_without_claiming_ack`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts broker disconnect wakes blocked subscription waiter with error rather than false SUBACK.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `W10` (`W`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101): Causal waiter-correlation mutation restoring shared SUBACK waiter causes detectable cross-talk.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d41_owner_rendezvous.py::test_mutation_shared_suback_waiter_misattributed_to_two_subscriptions`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts test-only shared waiter mutation causes detectable misattribution across concurrent subscriptions.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q01` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (100, 121): 10 repetitions of real late PUBACK loss after publish on live Mosquitto 2.0.23 with DUP=1 wire retransmission.
2. **Exact Test File(s) & Full Expanded Node ID(s) (10):** `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[9]`
3. **Exact Assertion(s) / Causal Subcase(s):** All 10 exact `test_q01_real_late_puback_loss_after_publish[0..9]` nodes invoke `_normal_run(..., lost_puback_stop=True, qos_fault_mode='d40_external_late')` on real Mosquitto 2.0.23.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d36-d40wire-verified.xml` (blob `4ca1b36800657ac6962ae8199a34fd814d51e8e7`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Live D53 runtime (/home/user/p1-runtime-d53, Mosquitto 2.0.23 + f04_identity_forward.so, paho-mqtt 2.1.0, C13=0466936d...) at 705c417a (equivalent to 6aa76ac0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q02` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (100, 121): 10 repetitions of real early PUBACK loss during publish on live Mosquitto 2.0.23 with DUP=1 wire retransmission.
2. **Exact Test File(s) & Full Expanded Node ID(s) (10):** `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[9]`
3. **Exact Assertion(s) / Causal Subcase(s):** All 10 exact `test_q02_real_early_puback_loss_during_publish[0..9]` nodes invoke `_normal_run(..., lost_puback_stop=True, qos_fault_mode='d40_external_early')` on real Mosquitto 2.0.23.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d36-d40wire-verified.xml` (blob `4ca1b36800657ac6962ae8199a34fd814d51e8e7`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Live D53 runtime (/home/user/p1-runtime-d53, Mosquitto 2.0.23 + f04_identity_forward.so, paho-mqtt 2.1.0, C13=0466936d...) at 705c417a (equivalent to 6aa76ac0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q03` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (101, 121): 6 repetitions of original lost-PUBACK connected STOP scenario.
2. **Exact Test File(s) & Full Expanded Node ID(s) (6):** `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[0]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[1]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[2]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[3]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[4]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[5]`
3. **Exact Assertion(s) / Causal Subcase(s):** All 6 exact `test_q03_original_lost_puback_scenario_six_repetitions[0..5]` nodes invoke `_normal_run(..., qualified=True, measurement=True, lost_puback_stop=True)` on real Mosquitto 2.0.23.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Live D53 runtime (/home/user/p1-runtime-d53, Mosquitto 2.0.23 + f04_identity_forward.so, paho-mqtt 2.1.0, C13=0466936d...) at 705c417a (equivalent to 6aa76ac0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q04` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Same legitimate client and applicable continuing session for retransmission.
2. **Exact Test File(s) & Full Expanded Node ID(s) (26):** `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[9]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[9]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[0]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[1]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[2]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[3]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[4]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[5]`
3. **Exact Assertion(s) / Causal Subcase(s):** Wrapper trace: `test_q01`[0..9], `test_q02`[0..9], `test_q03`[0..5] -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L464-475 (`transport._network_owner.resume_reconnect()`, `assert reconnected.wait(8) and transport.session_present`, same client instance & client_id).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d36-d40wire-verified.xml` (blob `4ca1b36800657ac6962ae8199a34fd814d51e8e7`), `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Live D53 runtime (/home/user/p1-runtime-d53, Mosquitto 2.0.23 + f04_identity_forward.so, paho-mqtt 2.1.0, C13=0466936d...) at 705c417a (equivalent to 6aa76ac0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q05` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Same exact MID and canonical payload.
2. **Exact Test File(s) & Full Expanded Node ID(s) (26):** `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[9]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[9]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[0]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[1]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[2]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[3]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[4]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[5]`
3. **Exact Assertion(s) / Causal Subcase(s):** Wrapper trace: all 26 `Q01-Q03` nodes -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L479-510 (raw TLS wire decoder `wire_publishes` asserts `len(captured)==2`, identical `mid == packets[0][0]`, `matches_application_payload`, `packets[0][:4]==packets[1][:4]`, `not captured[0]['dup'] and captured[1]['dup'] is True`).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d36-d40wire-verified.xml` (blob `4ca1b36800657ac6962ae8199a34fd814d51e8e7`), `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Live D53 runtime (/home/user/p1-runtime-d53, Mosquitto 2.0.23 + f04_identity_forward.so, paho-mqtt 2.1.0, C13=0466936d...) at 705c417a (equivalent to 6aa76ac0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q06` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Zero additional application resend.
2. **Exact Test File(s) & Full Expanded Node ID(s) (26):** `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[9]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[9]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[0]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[1]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[2]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[3]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[4]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[5]`
3. **Exact Assertion(s) / Causal Subcase(s):** Wrapper trace: all 26 `Q01-Q03` nodes -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L478 & L519 (`assert len(app_publishes)==1 and len(packets)==2`; second `gw.dispatch_claimed` asserts `refused['wire']=='not_attempted' and len(app_publishes)==1`).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d36-d40wire-verified.xml` (blob `4ca1b36800657ac6962ae8199a34fd814d51e8e7`), `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Live D53 runtime (/home/user/p1-runtime-d53, Mosquitto 2.0.23 + f04_identity_forward.so, paho-mqtt 2.1.0, C13=0466936d...) at 705c417a (equivalent to 6aa76ac0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q07` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Exactly one simulated STOP effect.
2. **Exact Test File(s) & Full Expanded Node ID(s) (26):** `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[9]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[9]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[0]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[1]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[2]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[3]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[4]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[5]`
3. **Exact Assertion(s) / Causal Subcase(s):** Wrapper trace: all 26 `Q01-Q03` nodes -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L476-477 & L526 (`duplicate_execution['duplicate'] is True`, identical `ack`/`result`, `SELECT count(*) FROM device_commands WHERE intent='stop'` == `1`).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d36-d40wire-verified.xml` (blob `4ca1b36800657ac6962ae8199a34fd814d51e8e7`), `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Live D53 runtime (/home/user/p1-runtime-d53, Mosquitto 2.0.23 + f04_identity_forward.so, paho-mqtt 2.1.0, C13=0466936d...) at 705c417a (equivalent to 6aa76ac0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q08` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Exactly one durable confirmation.
2. **Exact Test File(s) & Full Expanded Node ID(s) (26):** `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[9]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[9]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[0]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[1]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[2]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[3]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[4]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[5]`
3. **Exact Assertion(s) / Causal Subcase(s):** Wrapper trace: all 26 `Q01-Q03` nodes -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L927, L936-937, L943-944 (`domain_reconciliation=='measurement_confirmed'`, replay returns `outcome=='duplicate'` & `domain_reconciled is False`, owner `status=='confirmed'`, single `pump_simulation_events WHERE event_type='confirm'`).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d36-d40wire-verified.xml` (blob `4ca1b36800657ac6962ae8199a34fd814d51e8e7`), `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Live D53 runtime (/home/user/p1-runtime-d53, Mosquitto 2.0.23 + f04_identity_forward.so, paho-mqtt 2.1.0, C13=0466936d...) at 705c417a (equivalent to 6aa76ac0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q09` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Exact authenticated 140 mL accounting in the specified historical scenario.
2. **Exact Test File(s) & Full Expanded Node ID(s) (26):** `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q01_real_late_puback_loss_after_publish[9]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[0]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[1]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[2]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[3]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[4]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[5]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[6]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[7]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[8]`; `tests/test_f04_d40_mqtt_wire.py::test_q02_real_early_puback_loss_during_publish[9]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[0]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[1]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[2]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[3]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[4]`; `tests/test_f04_d53_supervised_sender_qualification.py::test_q03_original_lost_puback_scenario_six_repetitions[5]`
3. **Exact Assertion(s) / Causal Subcase(s):** Wrapper trace: all 26 `Q01-Q03` nodes -> `tests/test_f04_normal_receiver_reconcile.py:_normal_run` L938, L954, L962, L985 (authenticated sensor measurement `7s * 1200 mL/min = 140 mL`, `delivered_today_ml == 140.0`, distinct from reservation, conserved across replay and conflicting-evidence attempts).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d36-d40wire-verified.xml` (blob `4ca1b36800657ac6962ae8199a34fd814d51e8e7`), `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Live D53 runtime (/home/user/p1-runtime-d53, Mosquitto 2.0.23 + f04_identity_forward.so, paho-mqtt 2.1.0, C13=0466936d...) at 705c417a (equivalent to 6aa76ac0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q10` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (100, 121): Causal wire-level DUP mutation discriminator proving missing DUP=1 on QoS 1 retransmission is detected.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d53_supervised_sender_qualification.py::test_q10_causal_wire_mutation_detects_missing_dup_flag`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts test-only clearing of Paho in-flight wait state emits `0x32 (DUP=False)` on retransmit and triggers `AssertionError`.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d54b-sender-regression-verified.xml` (blob `e49e5048aa94e983103dbafa84937d62ddca3060`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q11` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (test_f04_d40_network_owner.py): MqttNetworkOwner strictly serializes publish() against network loop.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d40_network_owner.py::test_q11_owner_serializes_publish_against_network_loop`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts zero concurrent overlap between `publish()` and network loop execution under `MqttNetworkOwner`.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `Q12` (`Q`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (test_f04_d40_network_owner.py): Causal owner-bypass mutation proves bypassing MqttNetworkOwner allows publish/loop overlap.
2. **Exact Test File(s) & Full Expanded Node ID(s) (1):** `tests/test_f04_d40_network_owner.py::test_q12_bypassing_owner_causally_allows_publish_loop_overlap`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts bypassing `MqttNetworkOwner` causally produces detectable publish/loop overlap.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`)
5. **Tested Subject & Runtime:** Clean-source git archive of 96a46a47 (byte-identical to 6aa76ac0 for all production code and all 28 ledger test files); live D53 runtime (/home/user/p1-runtime-d53, Python 3.12.12, OpenSSL 3.0.20, SQLite 3.50.4, Mosquitto 2.0.23, f04_identity_forward.so, paho-mqtt 2.1.0)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R01` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103, 107, 120): Interrupted ACTIVE F03 & F02 ordinary admission refusal + read-only non-mutating inspection.
2. **Exact Test File(s) & Full Expanded Node ID(s) (4):** `tests/test_f03_d43_interrupted_inspection.py::test_live_owner_and_clean_record_are_refused_without_mutation`; `tests/test_f03_d43_interrupted_inspection.py::test_populated_unclean_review_preserves_reserved_state_and_refuses_takeover`; `tests/test_f03_d43_interrupted_inspection.py::test_changed_source_on_final_recheck_refuses_without_updating_record`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts `f02_database.reopen`, `ManagedSimulation`, and `admit_owned` raise `ProvisioningError`/`OwnershipRecordError` on interrupted stores without mutating records.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R02` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Confirmed actual process termination.
2. **Exact Test File(s) & Full Expanded Node ID(s) (3):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_negative_controls_expiration_and_concurrent_writer_exclusion`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`; `tests/test_f03_d50_review_boundary.py::test_launch_binding_requires_actual_supervised_termination`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:594-638 sub-case `(g)` starts live supervised GatewayProcess (`l_bind.start()`, `wait_for('BROKER_SUBSCRIPTIONS_READY', 20)`) and asserts `execute_coupled_recovery(l_bind, valid_token)` raises `RecoveryRefused(match='not confirmed terminated')`; L207 `_setup_interrupted_world` enforces `process.kill_and_wait(5) < 0 and process.death_confirmed`; test_f03_d50_review_boundary.py proves launch binding refuses unterminated processes.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R03` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Review of populated persisted stores.
2. **Exact Test File(s) & Full Expanded Node ID(s) (5):** `tests/test_f04_d50_actual_review.py::test_d51_actual_populated_unresolved_review_and_external_signature`; `tests/test_f04_d50_actual_review.py::test_d51_actual_confirmed_lifecycle_review_and_external_signature`; `tests/test_f03_d50_review_boundary.py::test_canonical_database_review_reads_bytes_without_mutation`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`; `tests/test_f04_d42_disposable_review.py::test_populated_possible_send_survives_supervised_child_death_and_review`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d50_actual_review.py populates real F02/F03/Owner/Device SQLite stores (both `CONSISTENT_UNRESOLVED` and `CONSISTENT_CONFIRMED`) and executes read-only `excl.review_coupled(binding)` verifying `eligible_for_authorization is True` without DB mutation; test_f03_d50_review_boundary.py verifies canonical DB review reads bytes without mutation; test_f04_d52_durable_coupled_recovery.py:302-314 reviews populated interrupted stores before recovery.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R04` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Conservation of pending and possibly sent attempts and reservations.
2. **Exact Test File(s) & Full Expanded Node ID(s) (10):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`; `tests/test_f04_d42_disposable_review.py::test_populated_possible_send_survives_supervised_child_death_and_review`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_replacement_session_ownership_separation_and_d52_conservation`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_intent-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_f03_guard-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_both_guards-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_f02_baseline-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_f03_baseline-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[before_final_completion-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_completion-True]`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:283-290 verifies unresolved `f03_command_outbox` row `state == 'CLAIMED'`, `reserved_at_utc is not None`, `sent_at_utc is None`; L368-371, L410-415 & L455-465 prove `_snapshot_sqlite_safe(f03_path) == before_f03`, `('CLAIMED', None)` survives ordinary reopen and replacement restart; all 7 SIGKILL boundaries prove `_snapshot_sqlite_safe(f03_path) == before_f03`.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R05` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Cross-store causal provenance.
2. **Exact Test File(s) & Full Expanded Node ID(s) (8):** `tests/test_f04_d50_actual_review.py::test_d51_causal_negative_wrong_and_spoofed_factory_store[test_f04_d50_actual_review:wrong_owner_domains]`; `tests/test_f04_d50_actual_review.py::test_d51_causal_negative_wrong_and_spoofed_factory_store[test_f04_d50_actual_review:spoofed_owner_domains]`; `tests/test_f04_d50_actual_review.py::test_d51_causal_negative_provenance_accounting_external_and_unsupported_domain`; `tests/test_f03_d50_review_boundary.py::test_validate_instantiated_domain_bindings_positive_and_negative_controls`; `tests/test_f03_d50_review_boundary.py::test_stores_object_is_not_a_review_authority`; `tests/test_f03_d50_review_boundary.py::test_external_artifacts_manifest_rejects_malformed_declarations`; `tests/test_f03_d45_owner_store_exclusion.py::test_aliased_or_wrong_owner_store_is_refused`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`
3. **Exact Assertion(s) / Causal Subcase(s):** D50 negative controls reject wrong/spoofed factory stores, broken command/receipt/owner cross-store provenance, malformed external artifact manifests, and aliased owner stores; `test_d52_positive_coupled_recovery_restart_and_audit_chain` L333-366 & L496-505 verify F02/F03 provenance links (`journal_tail_sha256 == entry_sha256`, `previous_sha256` audit chain).
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R06` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Exact accounting conservation.
2. **Exact Test File(s) & Full Expanded Node ID(s) (11):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint`; `tests/test_f04_d50_actual_review.py::test_d51_actual_confirmed_lifecycle_review_and_external_signature`; `tests/test_f04_d50_actual_review.py::test_d51_causal_negative_provenance_accounting_external_and_unsupported_domain`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_intent-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_f03_guard-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_both_guards-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_f02_baseline-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_f03_baseline-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[before_final_completion-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_completion-True]`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:292-314, 368-371, 464-465 verify `reservation_ml == 150.0`, `exact_accounting_review['verified'] is True`, and `_snapshot_sqlite_safe(owner_path) == before_owner` across recovery & restart; `test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint` preserves `140.0 mL` confirmed accounting across WAL checkpoint recovery; `test_f04_d50_actual_review.py` verifies exact `Fraction` accounting and rejects corrupted accounting.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R07` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Missing recovery authority refused.
2. **Exact Test File(s) & Full Expanded Node ID(s) (4):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_negative_controls_expiration_and_concurrent_writer_exclusion`; `tests/test_f04_d42_test_authorization.py::test_invalid_review_permission_is_refused_without_consuming_token[missing]`; `tests/test_f04_d42_test_authorization.py::test_invalid_review_permission_is_refused_without_consuming_token[malformed]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_execute_coupled_recovery_rejects_untrusted_inputs`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:525-530 sub-case `(a)` asserts `execute_coupled_recovery(binding, None)` and `execute_coupled_recovery(binding, {})` raise `RecoveryRefused` with `not journal_path.exists()`; `test_invalid_review_permission_is_refused_without_consuming_token[missing]` & `[malformed]` refuse missing/malformed permission without consuming token; `test_execute_coupled_recovery_rejects_untrusted_inputs` rejects missing/untrusted inputs.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R08` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Forged recovery authority refused.
2. **Exact Test File(s) & Full Expanded Node ID(s) (7):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_negative_controls_expiration_and_concurrent_writer_exclusion`; `tests/test_f03_d50_review_boundary.py::test_invalid_review_key_refused[]`; `tests/test_f03_d50_review_boundary.py::test_invalid_review_key_refused[not a key]`; `tests/test_f03_d50_review_boundary.py::test_invalid_review_key_refused[-----BEGIN PUBLIC KEY-----\nAAAA\n-----END PUBLIC KEY-----\n]`; `tests/test_f04_d42_test_authorization.py::test_invalid_review_permission_is_refused_without_consuming_token[forged]`; `tests/test_f04_d42_test_authorization.py::test_invalid_review_permission_is_refused_without_consuming_token[wrong_key]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_execute_coupled_recovery_rejects_untrusted_inputs`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:532-544 sub-cases `(b)` forged signature (`'A' * len`) & `(c)` wrong Ed25519 keypair raise `RecoveryRefused` with `not journal_path.exists()`; all 3 `test_invalid_review_key_refused[...]` nodes + `[forged]`/`[wrong_key]` in `test_f04_d42_test_authorization.py` reject forged/untrusted keys without consuming tokens.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R09` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Wrong assignment or changed reviewed state refused.
2. **Exact Test File(s) & Full Expanded Node ID(s) (4):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_negative_controls_expiration_and_concurrent_writer_exclusion`; `tests/test_f04_d42_test_authorization.py::test_invalid_review_permission_is_refused_without_consuming_token[wrong_packet]`; `tests/test_f03_d43_interrupted_inspection.py::test_changed_source_on_final_recheck_refuses_without_updating_record`; `tests/test_f03_d45_owner_store_exclusion.py::test_state_token_changes_after_protective_owner_mutation`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:578-592 sub-case `(f)` wrong assignment (`execute_coupled_recovery(w_other['binding'], valid_token)` raises `RecoveryRefused(match='review_sha256|authority')`) and L716-727 sub-case `(j)` post-review `pump_simulation_operations.updated_at` mutation raises `RecoveryRefused(match='fresh review or authority')`, `not journal.exists()`; `[wrong_packet]`, `test_changed_source_on_final_recheck...`, and `test_state_token_changes...` reinforce.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R10` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Authorization replay refused.
2. **Exact Test File(s) & Full Expanded Node ID(s) (4):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_completion-True]`; `tests/test_f04_d42_test_authorization.py::test_valid_test_signature_one_use_across_restart`; `tests/test_f04_d42_test_authorization.py::test_concurrent_test_token_consumption_has_one_winner`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:373-376 (immediate replay raises `RecoveryRefused(match='already consumed')`), L488-490 (cross-interruption replay on `binding2` raises `RecoveryRefused(match='already consumed')`), L836-837 (replay after `[after_completion-True]` SIGKILL boundary refused); `test_f04_d42_test_authorization.py` proves one-use across restart and concurrent single-winner consumption.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R11` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovery and writer exclusion.
2. **Exact Test File(s) & Full Expanded Node ID(s) (9):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_negative_controls_expiration_and_concurrent_writer_exclusion`; `tests/test_f03_d45_owner_store_exclusion.py::test_recovery_reserves_each_f03_and_f02_actual_database`; `tests/test_f03_d45_owner_store_exclusion.py::test_recovery_exclusion_blocks_real_owner_writer_then_releases`; `tests/test_f03_d45_owner_store_exclusion.py::test_recovery_lock_failure_releases_both_flocks`; `tests/test_f03_d45_owner_store_exclusion.py::test_recovery_does_not_create_missing_store`; `tests/test_f02_d47_checkpoint_gap.py::test_f02_checkpoint_transition_excludes_real_domain_writer`; `tests/test_f02_d48_managed_store_boundary.py::test_domain_initialization_refused_during_f02_provisioning[fresh]`; `tests/test_f02_d48_managed_store_boundary.py::test_domain_initialization_refused_during_f02_provisioning[copy]`; `tests/test_f02_d48_managed_store_boundary.py::test_unrelated_domain_store_remains_writable_during_recovery_exclusion`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:640-737 sub-cases `(h)` external device SQLite writer blocks recovery (`RecoveryRefused(match='device store exclusion|locked')`) & `(i)` mid-commit `_stage_hook=probe_concurrent_writers` proves all 5 OS subprocesses (device writer, owner writer, direct F02 `GreenhouseStore`, rival F03 `ownership_lock`, rival F02 `ManagedSimulation`) exit `rc == 1` while recovery completes cleanly; plus D45/D47/D48 exclusion controls.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R12` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Stale authorization refused.
2. **Exact Test File(s) & Full Expanded Node ID(s) (3):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_negative_controls_expiration_and_concurrent_writer_exclusion`; `tests/test_f04_d42_test_authorization.py::test_invalid_review_permission_is_refused_without_consuming_token[expired]`; `tests/test_f04_d42_test_authorization.py::test_invalid_review_permission_is_refused_without_consuming_token[future]`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:546-576 sub-cases `(d)` already-expired token raises `RecoveryRefused(match='expired')` and `(e)` borderline token valid at signature check (Call 1) but expired before Step 7 durable intent (Call 2) raises `RecoveryRefused(match='expired before durable recovery intent')` with zero journal or peer guards written; `test_f04_d42_test_authorization.py` `[expired]` & `[future]` also refuse without consuming tokens.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R13` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Interrupted recovery fails closed.
2. **Exact Test File(s) & Full Expanded Node ID(s) (30):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_intent-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_f03_guard-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_both_guards-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_f02_baseline-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_f03_baseline-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[before_final_completion-False]`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary[after_completion-True]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[incomplete_journal]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[missing_journal]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[incomplete_f02_guard]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[incomplete_f03_guard]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[missing_f02_guard]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[missing_f03_guard]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[symlink_f02_guard]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[public_f03_guard]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[contradictory_f02_baseline]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[contradictory_f03_baseline]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[missing_f02_coupled_field]`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings[missing_f03_coupled_field]`; `tests/test_f03_d45_recovery_admission.py::test_absence_preserves_ordinary_admission`; `tests/test_f03_d45_recovery_admission.py::test_incomplete_or_malformed_journal_blocks_ordinary_admission[intent]`; `tests/test_f03_d45_recovery_admission.py::test_incomplete_or_malformed_journal_blocks_ordinary_admission[missing-audit]`; `tests/test_f03_d45_recovery_admission.py::test_incomplete_or_malformed_journal_blocks_ordinary_admission[bad-digest]`; `tests/test_f03_d45_recovery_admission.py::test_incomplete_or_malformed_journal_blocks_ordinary_admission[unknown]`; `tests/test_f03_d45_recovery_admission.py::test_incomplete_or_malformed_journal_blocks_ordinary_admission[duplicate-key]`; `tests/test_f03_d45_recovery_admission.py::test_incomplete_or_malformed_journal_blocks_ordinary_admission[public-mode]`; `tests/test_f03_d45_recovery_admission.py::test_valid_audit_does_not_bypass_active_record`; `tests/test_f03_d45_recovery_admission.py::test_symlink_journal_refused`; `tests/test_f03_d45_recovery_admission.py::test_missing_or_unbound_completed_journal_is_refused`; `tests/test_f03_d45_recovery_admission.py::test_null_binding_is_not_legacy_absence`
3. **Exact Assertion(s) / Causal Subcase(s):** All 7 exact `test_d52_sigkill_interruption_at_durable_boundary` boundaries (`os.fork()` + `os.kill(SIGKILL)`) prove all 6 incomplete boundaries (`after_intent`, `after_f03_guard`, `after_both_guards`, `after_f02_baseline`, `after_f03_baseline`, `before_final_completion`) fail closed (`ProvisioningError`, `OwnershipRecordError`, `RecoveryRefused`) while conserving all 4 SQLite stores; all 12 `test_coupled_recovery_guard_refuses_incomplete_missing_or_contradictory_bindings` cases and all 11 `test_f03_d45_recovery_admission.py` nodes fail closed on incomplete/missing/symlink/public/contradictory recovery artifacts.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R14` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Explicitly authorized disposable recovery.
2. **Exact Test File(s) & Full Expanded Node ID(s) (4):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`; `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint`; `tests/test_f04_d42_signed_review_integration.py::test_signed_real_disposable_packet_does_not_authorize_takeover`; `tests/test_f02_d48_managed_store_boundary.py::test_real_wal_checkpoint_and_fingerprint_survive_refused_domain_writer`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:311-367 requires explicit external Ed25519 authorization over reviewed state (read-only verifier stays non-consuming), records `rec_f02['managed_runtime']['state']=='recovered'` & `rec_f03['provenance']=='reviewed_coupled_recovery'` with `0o600` journal & peer guards, and chains a 2nd explicit recovery; `test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint` executes explicit reviewed recovery + D48 WAL checkpointing; `test_signed_real_disposable_packet_does_not_authorize_takeover` proves disposable packet alone cannot authorize takeover.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R15` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Ordinary restart and exactly-once business-effect conservation.
2. **Exact Test File(s) & Full Expanded Node ID(s) (3):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`; `tests/test_f03_d52_coupled_guard_standalone.py::test_coupled_recovered_state_admits_both_orders_and_preserves_audit_history`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_replacement_session_ownership_separation_and_d52_conservation`
3. **Exact Assertion(s) / Causal Subcase(s):** test_f04_d52_durable_coupled_recovery.py:378-469 & 507-510 verifies ordinary `f02_database.reopen` + `ManagedSimulation` + `admit_owned` succeed cleanly, live Mosquitto 2.0.23 replacement gateway (`d52-supervised-replacement-1`, `clean_start=True`) runs 100 cycles with passive downlink observer proving `downlink_frames == []` (zero automatic resend), non-meta F03 tables conserved, and owner & device DB snapshots byte/row-identical (zero duplicate business effect); `test_coupled_recovered_state_admits_both_orders_and_preserves_audit_history` admits both F02->F03 & F03->F02 reopen orders; `test_f04_d54_real_session_loss.py` proves separated replacement restart after real broker restart.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

#### `OWN-R16` (`OWN-R`) — **`CLOSED`**
1. **Exact Controlling Requirement:** Recovered (103, 120, D54 Sec 4): End-to-end supervised replacement gateway restart with separated session ownership, zero automatic application resend, and full 4-store conservation across broker restart.
2. **Exact Test File(s) & Full Expanded Node ID(s) (2):** `tests/test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain`; `tests/test_f04_d54_real_session_loss.py::test_d54_real_broker_restart_replacement_session_ownership_separation_and_d52_conservation`
3. **Exact Assertion(s) / Causal Subcase(s):** Asserts live Mosquitto restart + killed GatewayProcess + D52 recovery + separated replacement gateway (`clean_start=True`, distinct `client_id`) produces `downlink_frames == []` and 4-store conservation.
4. **Actual JUnit Filename(s) & Blob(s):** `junit-d54e-cleansource-d40-d54-verified.xml` (blob `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `junit-d52bc-coupled-recovery-verified.xml` (blob `576ea4648d42a0e9d481ea13acf1e69bc6168237`), `junit-d54b-real-session-loss-verified.xml` (blob `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`)
5. **Tested Subject & Runtime:** Live D51/D53 Mosquitto 2.0.23 + seccomp GatewayProcess + real F02/F03/Owner/Device SQLite stores (re-verified clean-source in CS-D40-D54 on D53 runtime)
6. **Current Source Equivalence:** EQUIVALENT: git diff 96a46a47..6aa76ac0 touches 0 production files and 0 of the 28 ledger test files (28/28 byte-identical at 6aa76ac0)
7. **Final Bounded Disposition:** **`CLOSED`**

## 3. Report `128_D55` Correction: M3-E Authorized Additive & Original Fixture Tables (`F04_D56_M3E_REPORT_CORRECTION_01` — Section 6)
Report `128_D55` is preserved unchanged. Report `128_D55` Section 2 listed inaccurate additive and original `pump%` table names. The exact source-verified tables in `tests/test_m3_e_vent_cp03cb_review.py` (git blob `979702571e2a85b92c6c8aabf607fe8872d90e3c`) and `tests/fixtures/vent_legacy_v1_moving.sqlite3` (git blob `edcfbc9f8a7ad197e671e47a0e9759cd4307b1c9`) are:

- **Exact 8 Authorized Additive F04 Tables (`AUTHORIZED_F04_ADDITIVE_PUMP_TABLES`, `test_m3_e_vent_cp03cb_review.py:513-522`):**
  1. `pump_measurement_provenance`
  2. `pump_stop_admissions`
  3. `pump_stop_authorizations`
  4. `pump_stop_command_bindings`
  5. `pump_stop_publication_admissions`
  6. `pump_stop_publication_consumptions`
  7. `pump_stop_publication_intents`
  8. `pump_stop_receipt_provenance`
- **Exact 4 Original `pump%` Fixture Tables (`tests/fixtures/vent_legacy_v1_moving.sqlite3`, out of 10 total SQLite tables):**
  - `pump_simulation_cycles` (`1` row)
  - `pump_simulation_events` (`1` row)
  - `pump_simulation_operations` (`1` row)
  - `pump_simulation_policies` (`1` row)
- **All 10 Original Fixture Tables in `vent_legacy_v1_moving.sqlite3`:** `irrigation_events` (0), `irrigation_states` (1), `light_samples` (0), `pump_simulation_cycles` (1), `pump_simulation_events` (1), `pump_simulation_operations` (1), `pump_simulation_policies` (1), `vent_simulation_events` (12), `vent_simulation_operations` (3), `vent_simulation_states` (1).
- **Protected Production Store Preserved:** `services/persistence.py` git blob `2a8e6fbb61f18bd0d2e0c2edc4f96f9406a44c09` (byte-identical).
- **Applicable Receipt:** `junit-d55-m3e-full-suite-verified.xml` (blob `2a0cbad7330c5f5b4ac322ea69c38b6f2df4345a`, `23 passed, 0 failed, 0 skipped`) and combined `junit-d55-p5-obligations-verified.xml` (blob `19ad533ebc170956286d87b8841bb88da07f0208`). No rerun required.

## 4. Report `128_D55` Correction: A5 Historical Dictionary Names, Pins & Git Lineage (`F04_D56_A5_REPORT_CORRECTION_01` — Section 7)
Report `128_D55` is preserved unchanged. Report `128_D55` Section 1 used non-existent dictionary names (`CP02_A5_PROTECTED_BLOBS`, `CP03_D1_AMENDED_BLOBS`, `CP03_OE_AMENDED_BLOBS`), wrong historical pin prefixes (`4c990707`, `c44be6a1`, `39b86c5a`, `e646949b`, `e3852d62`, `519901fc`, `3e0a4a33`), and incomplete lineage for `iot/f03_inbox.py`. Below are the **exact verbatim source dictionaries** from `tests/test_f04_reuse_predicates.py` (git blob `50c90b92125e1b6334ce710a18d140e70f980dd3`):

- **`A5_CP02_PINS`:**
  - `iot/f01_contracts.py` = `33b3d633`
  - `iot/f02_ingest.py` = `8d42790c`
  - `iot/f02_sessions.py` = `bcead1bf`
  - `iot/f03_connected.py` = `5142eea4`
  - `iot/f03_schema.py` = `076f9773`
  - `iot/f03_wire.py` = `da9f8d5b`
  - `iot/f03_ledger.py` = `c7f87495`
  - `iot/f03_outbox.py` = `4b8340b9`
- **`A5_CP03_D1_AMENDED_PINS`:**
  - `iot/f03_connected.py` = `e0f924b9`
  - `iot/f03_contracts.py` = `0a3c491e`
  - `iot/f03_inbox.py` = `cd330708`
- **`A5_CP03_OE_AMENDED_PINS`:**
  - `iot/f03_connected.py` = `19ea616c`
  - `iot/f03_contracts.py` = `7276cc8e`
  - `iot/f03_inbox.py` = `42e17ef9`
- **`A5_PROTECTED_UNCHANGED_ANCHORS`:**
  - `iot/f01_contracts.py` = `33b3d6330de56f6df14e97790a25e30c21a0f45f`
  - `iot/f02_ingest.py` = `8d42790ced6b202bf4705d02aaa2d951c66239d1`
  - `iot/f02_sessions.py` = `bcead1bf72989914e2ec3cb73ac03e0d02223b6f`
  - `iot/f03_contracts.py` = `7276cc8e6e02c01c830c9f0b876b2679d9dd6794`
- **`A5_CP03_D55_AMENDED_PINS`:**
  - `iot/f03_connected.py` = `7635843784afdfe6e356321f6823dcfc5f469512`
  - `iot/f03_inbox.py` = `5eb034d20dc2afdd9809b364055db190e5cc7adf`
  - `iot/f03_schema.py` = `63bf999b60a0ee34043c626dca95774a39a0b4ee`
  - `iot/f03_wire.py` = `254a0a96407add4b077b06fe4e01ca8cff20b621`
  - `iot/f03_ledger.py` = `56148f146bd7d3265cac2bb8f51eaf7b5885f69c`
  - `iot/f03_outbox.py` = `a297c66a00dbf0137d5749da6574745f1cfafae5`

- **Authenticated Git Commit & Blob Lineage (`a3d19838` -> `6aa76ac0`):**
| Module | Exact Authenticated Commit -> Blob Lineage (Oldest -> Current at `6aa76ac0`) |
|---|---|
| `iot/f03_connected.py` | `a3d19838` (`5142eea4`) -> `b752f9b7` (`e0f924b9`) -> `9ac86415` (`19ea616c`) -> `020c6df8` (`5ca25023`) -> `dbcc1630` (`f798df56`) -> `c69dc237` (`9f458c68`) -> `1c1d0270` (`76358437`) |
| `iot/f03_contracts.py` | `a3d19838` (`ab9d9240`) -> `b752f9b7` (`0a3c491e`) -> `2637485c` (`7276cc8e`) |
| `iot/f03_inbox.py` | `a3d19838` (`c4861641`) -> `b752f9b7` (`cd330708`) -> `2637485c` (`42e17ef9`) -> `9061da50` (`5eb034d2`) |
| `iot/f03_schema.py` | `a3d19838` (`076f9773`) -> `c69dc237` (`ee2bb694`) -> `17f9ca84` (`4140d5c0`) -> `67b3a205` (`2f9a8a50`) -> `90246413` (`63bf999b`) |
| `iot/f03_wire.py` | `a3d19838` (`da9f8d5b`) -> `020c6df8` (`254a0a96`) |
| `iot/f03_ledger.py` | `a3d19838` (`c7f87495`) -> `da407b75` (`f0d5567f`) -> `dbcc1630` (`56877a6f`) -> `78d93680` (`a3feb180`) -> `c69dc237` (`56148f14`) |
| `iot/f03_outbox.py` | `a3d19838` (`4b8340b9`) -> `92612435` (`953440db`) -> `2d8f5d3e` (`139ff8d4`) -> `b4c57a81` (`a297c66a`) |
| `iot/f01_contracts.py` | `a3d19838` (`33b3d633`) -> `c69dc237` (`d15f0563`) -> `1c1d0270` (`33b3d633`) |
| `iot/f02_ingest.py` | `a3d19838` (`8d42790c`) |
| `iot/f02_sessions.py` | `a3d19838` (`bcead1bf`) |

- **Explicit Lineage Note on `iot/f03_inbox.py` & `iot/f01_contracts.py`:** `iot/f03_inbox.py` existed at `a3d19838` (`c4861641`) though omitted from `A5_CP02_PINS`, then evolved via `b752f9b7` (`cd330708`, D1) -> `2637485c` (`42e17ef9`, OE) -> `9061da50` (`5eb034d2`, D55). `iot/f01_contracts.py` was modified transiently in `c69dc237` (`d15f0563`) and restored byte-identical to `33b3d6330de56f6df14e97790a25e30c21a0f45f` in `1c1d0270`.
- **Standing Boundary:** `A5_R1_Q02` standalone governance acceptance is **`NOT_CLAIMED`**.

## 5. Report `128_D55` Correction: P5 Official vs Execution Reference (`F04_D56_PARALLEL_REFERENCE_CORRECTION_01` — Section 8)
Report `128_D55` Section 3 and the D55 return misidentified `5cc059968237dd4ef87b4fdd90746bef876bad7e` as the official P5 reference. Authenticated `gh api` readback confirms:

| Parallel Lane / Ref | Branch | Authenticated Commit SHA | Governance Status |
|---|---|---|---|
| **P5 Execution** | `arena/f5cabea4-agrisence` | `5cc059968237dd4ef87b4fdd90746bef876bad7e` | Execution branch only (NOT official P5 ref) |
| **P5 Official** | `parallel/p5-g01-storage-auth` | `72f23bf90bee5f4e4ff78526ad5ff6a1535b457b` | `P5_OFFICIAL_ADVANCEMENT=NOT_AUTHORIZED`, `P5_ACTUAL_IMPORT=PENDING`, `P5_SHARED_OBLIGATIONS=6_OF_6_ACCEPTED_BOUNDED` |
| **P6 Official** | `parallel/p6-g03-camera-inference` | `d14cd7a4b8fbd6537912ef7c57d79a3f92d53de1` | Bounded untouched |
| **P7 Official** | `parallel/p7-g04-alerts-notifications` | `dbad70eb21ea8e12644b78b600b69e34ee35cf97` | Bounded untouched |
| **P8 Official** | `parallel/p8-m5-release-preparation` | `566f06ab951ca0465d83261590d0f9937a50d422` | Bounded untouched |

- `P1_TO_P8_GENERAL_CENTRAL_INTAKE=8_OF_8_BOUNDED`. Zero P1–P8 merges or imports performed.

## 6. Final Exact-Subject CP03 Qualification Inventory (Section 9)
### 6.1 Truthful Binding of Tested Content & Category Separation
- **No Invented Tested Commit:** In D55, `test_f04_reuse_predicates.py` (`50c90b92...`), `test_m3_e_vent_cp03cb_review.py` (`97970257...`), and the 4 D55 JUnit receipts were executed on the live D53 runtime against the working tree immediately prior to creating D55 commit `6aa76ac067d43dc5d85ad347c25b514bd3164971`. No separate immutable pre-execution Git commit existed; equivalence is established directly from the published `6aa76ac0` tree (`b301491e...`), whose `git diff 4b32f5f6..6aa76ac0` contains **only** those exact 2 test blobs (`50c90b92...`, `97970257...`) plus the 6 D55 evidence files, with **zero** production modifications relative to `4b32f5f6` / `96a46a47`.
- **Preserved D54-E Matrix (`846/850` — NEVER relabeled as an all-pass 850-node matrix):** `HISTORICAL_MATRIX_TOTAL=850`, `HISTORICAL_MATRIX_PASS=846`, `HISTORICAL_MATRIX_FAIL=4`, `HISTORICAL_MATRIX_SKIP=0`, `HIST382_IDENTITIES_PRESENT=382_OF_382`.

| Category | Item / Campaign | Receipt & Exact Blob | Outcome & Exact Accounting |
|---|---|---|---|
| `FRESH_EXECUTION` (D55 Entry A06) | Mandatory A06 live D53 runtime entry verification | `junit-d55-a06-entry-verified.xml` (`3727860f3c5cfe4c99fc5e58401c3a61df738716`) | `10p/0f/0s` (live D53 runtime; matches A06 binding `ffc9c033...`; entry re-verification, not a new final-subject rerun) |
| `FRESH_EXECUTION` (D55 A5) | Bounded A5 pin amendment & causal drift controls | `junit-d55-a5-amendment-verified.xml` (`78b58fb4f64abc5c5402fcbe06a36a33b55ed3d6`) | `10p/0f/0s` (`ACCEPTED_BOUNDED`) |
| `FRESH_EXECUTION` (D55 M3-E) | Full standalone M3-E suite + 3-case negative control | `junit-d55-m3e-full-suite-verified.xml` (`2a0cbad7330c5f5b4ac322ea69c38b6f2df4345a`) | `23p/0f/0s` (`ACCEPTED_BOUNDED`) |
| `FRESH_EXECUTION` (D55 P5) | Combined live D53 P5 6/6 obligation closure | `junit-d55-p5-obligations-verified.xml` (`19ad533ebc170956286d87b8841bb88da07f0208`) | `43p/0f/0s` (`6_OF_6_ACCEPTED_BOUNDED`; `53` distinct nodes across all 4 D55 receipts) |
| `PRESERVED_EQUIVALENT_EVIDENCE` | Mandatory A06 runtime binding (D54-A) | `junit-d54a-a06-rebind-verified.xml` (`9a10ed3d64229886be65cf4a1a0d053864b131af`) | `10p/0f/0s` (identical 10-node set to D55 entry A06) |
| `PRESERVED_EQUIVALENT_EVIDENCE` | D52 durable coupled recovery + 7/7 SIGKILL | `junit-d52bc-coupled-recovery-verified.xml` (`576ea4648d42a0e9d481ea13acf1e69bc6168237`) | `129p/0f/0s` (source-identical in `CS-D40-D54`) |
| `PRESERVED_EQUIVALENT_EVIDENCE` | D53 isolated clean-source & D54-B sender regression | `junit-d53-isolated-clean-source-verified.xml` (`1e55cc400d1950eddbe6d23928a1a661fb6fa6c4`), `junit-d54b-sender-regression-verified.xml` (`e49e5048aa94e983103dbafa84937d62ddca3060`) | `211p/0f/0s` + `50p/0f/0s` |
| `PRESERVED_EQUIVALENT_EVIDENCE` | D54-B real Mosquitto 2.0.23 session eviction & restart | `junit-d54b-real-session-loss-verified.xml` (`6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf`) | `3p/0f/0s` |
| `PRESERVED_EQUIVALENT_EVIDENCE` | D54-C D37 connected stress & owner accounting cost | `junit-d54c-connected-stress-verified.xml` (`1f104087859b1f1193418a0770ca7ad3a24f9846`), `junit-d54c-owner-accounting-measurement.xml` (`d8f5df36b308cd3373f5c3410ba943c23b3f1952`) | `3p/0f/0s` + `1p/0f/0s` (`N=10..5000` measured) |
| `PRESERVED_EQUIVALENT_EVIDENCE` | D54-D A6 broker-journal discharge | `junit-d54d-a6-discharge-verified.xml` (`fded8205504694b447f018033f02a779c98dcf5d`) | `10p/0f/0s` |
| `PRESERVED_EQUIVALENT_EVIDENCE` | D54-E clean-source Shards A, C, frozen-F01 Git check & `HIST-382` | `CS-D40-D54` (`7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2`), `CS-EXTRA` (`19a1caba90d1fb4dd2aa72c068f768251e4e245c`), `junit-d54e-d38-frozen-f01-git-verified.xml` (`460e5a599efc2e491c04b69064b8ae685ec09b5d`), 6 `HIST-382` shards | `156p`, `218p`, `22p`, `382/382` (`HIST-382`) |
| `PRESERVED_EQUIVALENT_EVIDENCE` | Corrected 75/75 D56 control ledger | `129_D56_CONTROL_LEDGER_AND_INVENTORY.json` | `75/75 CLOSED` (`0` missing predicates) |
| `HISTORICAL_NON_PASS` | 2 historical A5 failures (pre-D55 pins) | `junit-d54d-p5-shared-initial.xml` (`fb57a2f89524cef24863a4b820a20219c4b47bb9`) | `15p/3f/0s` (2 A5 + 1 M3-E fail; preserved unchanged; resolved in D55) |
| `HISTORICAL_NON_PASS` | Git-object-dependent F01 archive fail (3rd of 4 D54-E fails) | `junit-d54e-cleansource-d36-d40wire-verified.xml` (`4ca1b36800657ac6962ae8199a34fd814d51e8e7`) | `81p/2f/0s` (`test_f01_matches_accepted_git_blob` failed only for absent `.git/` in `git archive`; passes `22/22` in Git checkout) |
| `SUPERSEDED_HISTORICAL_CHECK` | Historical D36 canonical runtime fail (4th of 4 D54-E fails) | `junit-d54e-cleansource-d36-d40wire-verified.xml` (`4ca1b36800657ac6962ae8199a34fd814d51e8e7`) | Superseded by D53 A06 binding `f04_a06_binding.py` (`ffc9c033...`, `10/10` PASS) |
| `SUPERSEDED_HISTORICAL_CHECK` | Pre-D40 `test_f04_d38_qos_repeated.py` & untracked failed D49 prototype `test_f04_d49_actual_recovery.py` | Preserved exclusion + `junit-d49-actual-recovery-initial.xml` | Superseded by deterministic D40/D53 wire suite (`40/40`) and committed D50–D52 durable recovery suite |
| `OPEN_OR_BLOCKED_REQUIREMENT` | `A6_INT_01` strict managed-SQLite open-call reconciliation; `B23_SPECIFIC_NEGATIVE_CAUSE`; `OWNER_ACCOUNTING_COST_RESIDUAL` | Carried forward explicitly (Sec 7 below) | `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE`; `B23=NOT_ESTABLISHED`; `OWNER_COST=MEASURED_OPEN_FOR_INTEGRATED_SCALABILITY` |

### 6.2 Exact 53 Distinct Test Node Identities Across the 4 D55 JUnit Receipts (Zero Double Counting)
The 4 D55 receipts contain `10 + 10 + 23 + 43 = 86` test executions covering **`53` distinct test node identities** (`33` exact overlaps between `junit-d55-a5-amendment-verified.xml` / `junit-d55-m3e-full-suite-verified.xml` and `junit-d55-p5-obligations-verified.xml`):

1. `tests.test_f03_cp03_entry::test_A06_runtime_identity_is_the_qualified_one` <- `junit-d55-a06-entry-verified.xml`
2. `tests.test_f04_a5_a6_discharge::test_A5_1_the_reusable_wrapper_refuses_before_any_isolation` <- `junit-d55-p5-obligations-verified.xml`
3. `tests.test_f04_a5_a6_discharge::test_A5_2_an_untrusted_operation_token_is_refused_before_execution` <- `junit-d55-p5-obligations-verified.xml`
4. `tests.test_f04_a5_a6_discharge::test_A5_3_the_executor_is_contained_and_failures_propagate_attributably` <- `junit-d55-p5-obligations-verified.xml`
5. `tests.test_f04_a5_a6_discharge::test_A5_4_a_broker_scoped_probe_is_not_a_wrapper_discharge` <- `junit-d55-p5-obligations-verified.xml`
6. `tests.test_f04_a5_a6_discharge::test_A6_1_connection_open_accounting_comes_from_the_broker_not_the_test` <- `junit-d55-p5-obligations-verified.xml`
7. `tests.test_f04_a5_a6_discharge::test_A6_2_attestation_completeness_every_delivery_carries_an_attestation` <- `junit-d55-p5-obligations-verified.xml`
8. `tests.test_f04_a5_a6_discharge::test_A6_3_a_stray_attestation_is_not_accepted_as_its_own_proof` <- `junit-d55-p5-obligations-verified.xml`
9. `tests.test_f04_a5_a6_discharge::test_A6_4_parent_child_population_conservation_is_read_from_the_journal` <- `junit-d55-p5-obligations-verified.xml`
10. `tests.test_f04_a5_a6_discharge::test_A6_5_node_counts_are_not_connection_conservation` <- `junit-d55-p5-obligations-verified.xml`
11. `tests.test_f04_a5_a6_discharge::test_C06_states_its_own_boundary` <- `junit-d55-p5-obligations-verified.xml`
12. `tests.test_f04_d40_a06_binding::test_A06_N01_wrong_executing_interpreter` <- `junit-d55-a06-entry-verified.xml`
13. `tests.test_f04_d40_a06_binding::test_A06_N02_wrong_runtime_target` <- `junit-d55-a06-entry-verified.xml`
14. `tests.test_f04_d40_a06_binding::test_A06_N03_modified_binding_manifest` <- `junit-d55-a06-entry-verified.xml`
15. `tests.test_f04_d40_a06_binding::test_A06_N04_incorrect_c13_fingerprint` <- `junit-d55-a06-entry-verified.xml`
16. `tests.test_f04_d40_a06_binding::test_A06_N05_incorrect_native_identity` <- `junit-d55-a06-entry-verified.xml`
17. `tests.test_f04_d40_a06_binding::test_A06_N06_incorrect_broker_and_plugin_identity[broker-mosquitto-2.0.23/src/mosquitto]` <- `junit-d55-a06-entry-verified.xml`
18. `tests.test_f04_d40_a06_binding::test_A06_N06_incorrect_broker_and_plugin_identity[plugin-f04_identity_forward.so]` <- `junit-d55-a06-entry-verified.xml`
19. `tests.test_f04_d40_a06_binding::test_A06_N07_unapproved_replacement_binding` <- `junit-d55-a06-entry-verified.xml`
20. `tests.test_f04_d40_a06_binding::test_A06_N08_missing_mandatory_runtime` <- `junit-d55-a06-entry-verified.xml`
21. `tests.test_f04_reuse_predicates::test_a5_basis_is_amended_only_where_cp03_d1_was_authorized` <- `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml`
22. `tests.test_f04_reuse_predicates::test_a5_d55_causal_discriminator_rejects_drift_inside_amended_set` <- `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml`
23. `tests.test_f04_reuse_predicates::test_a5_d55_causal_discriminator_rejects_unauthorized_drift_outside_amended_set` <- `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml`
24. `tests.test_f04_reuse_predicates::test_a5_d55_historical_pins_remain_preserved_and_non_conflated` <- `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml`
25. `tests.test_f04_reuse_predicates::test_a5_protected_f01_and_f02_are_still_byte_unchanged_by_d1` <- `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml`
26. `tests.test_f04_reuse_predicates::test_a5_relevant_blobs_are_unchanged_by_cp02` <- `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml`
27. `tests.test_f04_reuse_predicates::test_cp02_new_modules_consume_no_a6_mechanism` <- `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml`
28. `tests.test_f04_reuse_predicates::test_preserved_a6_facts_are_still_stated_where_they_belong` <- `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml`
29. `tests.test_f04_reuse_predicates::test_the_a06_file_is_not_cited_as_a6_evidence_in_cp02` <- `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml`
30. `tests.test_f04_reuse_predicates::test_the_frozen_ledger_schema_is_unchanged` <- `junit-d55-a5-amendment-verified.xml`, `junit-d55-p5-obligations-verified.xml`
31. `tests.test_m3_e_vent_cp03cb_review::test_b_r1_http_unknown_and_window_mismatch_share_one_404` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
32. `tests.test_m3_e_vent_cp03cb_review::test_b_r1_legacy_operation_reads_remain_windowless_compatible` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
33. `tests.test_m3_e_vent_cp03cb_review::test_b_r1_windowless_read_of_windowed_operation_rejected` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
34. `tests.test_m3_e_vent_cp03cb_review::test_b_r2_contradictory_position_trust_projection_rejected` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
35. `tests.test_m3_e_vent_cp03cb_review::test_b_r2_legacy_reconciliation_visible_and_never_resolved` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
36. `tests.test_m3_e_vent_cp03cb_review::test_b_r2_normal_movement_is_not_failure_but_failure_stays_visible` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
37. `tests.test_m3_e_vent_cp03cb_review::test_b_r2_simultaneous_movement_group_evaluation_never_eligible` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
38. `tests.test_m3_e_vent_cp03cb_review::test_b_r2_simultaneous_window_movement_over_http` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
39. `tests.test_m3_e_vent_cp03cb_review::test_b_r2_untrusted_projection_never_recommends_movement` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
40. `tests.test_m3_e_vent_cp03cb_review::test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
41. `tests.test_m3_e_vent_cp03cb_review::test_b_r3_d55_negative_discriminator_rejects_unexpected_pump_table_or_lost_history` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
42. `tests.test_m3_e_vent_cp03cb_review::test_b_r3_future_schema_version_rejected_before_any_ddl` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
43. `tests.test_m3_e_vent_cp03cb_review::test_b_r3_migration_recheck_inside_txn_no_reseed_of_new_operations` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
44. `tests.test_m3_e_vent_cp03cb_review::test_c1_legacy_reconciliation_visibility_is_scope_isolated` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
45. `tests.test_m3_e_vent_cp03cb_review::test_c1_unexpected_operational_error_propagates` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
46. `tests.test_m3_e_vent_cp03cb_review::test_c2_contradictory_trust_never_emits_trusted_position` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
47. `tests.test_m3_e_vent_cp03cb_review::test_c2_service_projection_carries_active_command_status` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
48. `tests.test_m3_e_vent_cp03cb_review::test_c2_valid_pending_acknowledgment_stays_trusted` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
49. `tests.test_m3_e_vent_cp03cb_review::test_c3_seed_uses_structural_identity_for_legacy_plot_names` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
50. `tests.test_m3_e_vent_cp03cb_review::test_e1_legacy_gate_blocks_new_movement_same_scope_only` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
51. `tests.test_m3_e_vent_cp03cb_review::test_e1_legacy_gate_start_defers_until_reconciled` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
52. `tests.test_m3_e_vent_cp03cb_review::test_e1_legacy_gate_start_exempts_only_the_operation_itself` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`
53. `tests.test_m3_e_vent_cp03cb_review::test_e1_position_trust_gap_simultaneous_ops_without_singular_command` <- `junit-d55-m3e-full-suite-verified.xml`, `junit-d55-p5-obligations-verified.xml`

### 6.3 Complete 23-Receipt Verified JUnit Inventory & Git Blob Manifest
| # | JUnit Receipt Filename | Exact Git Blob SHA-1 (`6aa76ac0`) | Bytes | Total | Pass | Fail | Error | Skip |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | `junit-d52bc-coupled-recovery-verified.xml` | `576ea4648d42a0e9d481ea13acf1e69bc6168237` | 18985 | 129 | 129 | 0 | 0 | 0 |
| 2 | `junit-d53-isolated-clean-source-verified.xml` | `1e55cc400d1950eddbe6d23928a1a661fb6fa6c4` | 31082 | 211 | 211 | 0 | 0 | 0 |
| 3 | `junit-d54a-a06-rebind-verified.xml` | `9a10ed3d64229886be65cf4a1a0d053864b131af` | 1486 | 10 | 10 | 0 | 0 | 0 |
| 4 | `junit-d54b-real-session-loss-verified.xml` | `6e9671e7a0032ce8112d5d2d3675d6d7fc197cbf` | 728 | 3 | 3 | 0 | 0 | 0 |
| 5 | `junit-d54b-sender-regression-verified.xml` | `e49e5048aa94e983103dbafa84937d62ddca3060` | 7432 | 50 | 50 | 0 | 0 | 0 |
| 6 | `junit-d54c-connected-stress-verified.xml` | `1f104087859b1f1193418a0770ca7ad3a24f9846` | 707 | 3 | 3 | 0 | 0 | 0 |
| 7 | `junit-d54c-owner-accounting-measurement.xml` | `d8f5df36b308cd3373f5c3410ba943c23b3f1952` | 409 | 1 | 1 | 0 | 0 | 0 |
| 8 | `junit-d54d-a6-discharge-verified.xml` | `fded8205504694b447f018033f02a779c98dcf5d` | 1621 | 10 | 10 | 0 | 0 | 0 |
| 9 | `junit-d54d-p5-shared-initial.xml` | `fb57a2f89524cef24863a4b820a20219c4b47bb9` | 6219 | 18 | 15 | 3 | 0 | 0 |
| 10 | `junit-d54e-cleansource-d40-d54-verified.xml` | `7433e607c75e0b81a9bf61ef7a92b9a1a0c541b2` | 23740 | 156 | 156 | 0 | 0 | 0 |
| 11 | `junit-d54e-cleansource-d36-d40wire-verified.xml` | `4ca1b36800657ac6962ae8199a34fd814d51e8e7` | 14575 | 83 | 81 | 2 | 0 | 0 |
| 12 | `junit-d54e-cleansource-f04-cp03-extra-verified.xml` | `19a1caba90d1fb4dd2aa72c068f768251e4e245c` | 30195 | 218 | 218 | 0 | 0 | 0 |
| 13 | `junit-d54e-d38-frozen-f01-git-verified.xml` | `460e5a599efc2e491c04b69064b8ae685ec09b5d` | 3781 | 22 | 22 | 0 | 0 | 0 |
| 14 | `junit-d54e-hist-half1-verified.xml` | `79dd977d809c1252bd7922ab8e2ee760361f6b44` | 24055 | 188 | 188 | 0 | 0 | 0 |
| 15 | `junit-d54e-hist-half2a-verified.xml` | `b8cb12dc6ed2302f96a77507bf842c44757981ce` | 18554 | 131 | 131 | 0 | 0 | 0 |
| 16 | `junit-d54e-hist-half2b-part2-verified.xml` | `9112f6b635b7786e95df73d6ffec0d5190ac7558` | 3582 | 23 | 23 | 0 | 0 | 0 |
| 17 | `junit-d54e-hist-half2b-dr-R-verified.xml` | `5e105937ac1ad6e3786157a6f1780bc6865ed926` | 2548 | 16 | 16 | 0 | 0 | 0 |
| 18 | `junit-d54e-hist-half2b-dr-S-verified.xml` | `74ca485976bd9c00bc23fce82571ffac05412e5d` | 1998 | 12 | 12 | 0 | 0 | 0 |
| 19 | `junit-d54e-hist-half2b-dr-D-verified.xml` | `7132abbb0810eae18d4cbf9ae4a2d594453a9fe8` | 2553 | 16 | 16 | 0 | 0 | 0 |
| 20 | `junit-d55-a06-entry-verified.xml` | `3727860f3c5cfe4c99fc5e58401c3a61df738716` | 1486 | 10 | 10 | 0 | 0 | 0 |
| 21 | `junit-d55-a5-amendment-verified.xml` | `78b58fb4f64abc5c5402fcbe06a36a33b55ed3d6` | 1582 | 10 | 10 | 0 | 0 | 0 |
| 22 | `junit-d55-m3e-full-suite-verified.xml` | `2a0cbad7330c5f5b4ac322ea69c38b6f2df4345a` | 3439 | 23 | 23 | 0 | 0 | 0 |
| 23 | `junit-d55-p5-obligations-verified.xml` | `19ad533ebc170956286d87b8841bb88da07f0208` | 6150 | 43 | 43 | 0 | 0 | 0 |

## 7. CP03 A6 Non-Consumption Call-Path Audit & Downstream G01/G02 Obligations (Section 10)
- **Bounded CP03 Source & Call-Path Audit (Not Solely CP02 Token-Scan Test):** Across all **`100`** production `.py` files (`iot/` `57` + `services/` `21` + `api/` `3` = `81` core files, plus `scripts/` `19`):
  - `iot/f02c_worker` is referenced **ONLY** inside `iot/f02c_worker.py` itself (`0` references in any `iot/f03_*.py`, `iot/f04_*.py`, `services/*.py`, `api/*.py`, or `scripts/*.py` module).
  - `iot/f03_owned_recovery.py` uses **strictly** D51 `f04-launch-factory-attestation/1` (`L517`, `L938–974`, `L1136–1199`) for supervised gateway domain-adapter binding and read-only `iot.f02c_schema.{extension_present, validate_extension}` (`L710–746`, `L3275–3277`), consuming **zero** `A6_INT_01` managed-SQLite open-call reconciliation records.
  - `iot/f04_*` (`f04_broker_verifier.py`, `f04_gateway.py`, `f04_mqtt_adapter.py`, `f04_supervised_gateway.py`) uses `BrokerVerifier` (Mosquitto broker-plugin credential correspondence) and `SimulationExecutor` (`iot/f02_b23_executor.py`), consuming **zero** `A6_INT_01` managed-SQLite open-call reconciliation records.
- **Exact Retained Dispositions & G01/G02 Downstream Obligations (Preserving All Applicable F04/F05 Gates):**
  1. **`A6_INT_01 = OPEN_BLOCKING_APPLICABLE_REUSE`:** Blocks any downstream checkpoint (`G01`/`G02`/reuse claim) that consumes `f02c_worker` / A6 managed-SQLite open-call reconciliation records until strict reconciliation of managed SQLite open calls against authoritative attestations is completed. Not converted into a documentation-only residual.
  2. **`B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED`:** Preserved unchanged (`ACTUAL_WORKER_ENTRY_REFUSAL = OWNERSHIP_GATE`).
  3. **`OWNER_ACCOUNTING_COST_RESIDUAL = MEASURED_OPEN_FOR_INTEGRATED_SCALABILITY`:** Preserved for explicit G01/G02 successor integrated scalability qualification (materialized/indexed accounting decision over `PumpSimulation.accounting_for_resource()`, keeping `services/pump_simulation.py` `483db59a...` untouched under CP03 and preserving exact `Fraction` accounting).
  4. **`P5_ACTUAL_IMPORT = PENDING` & `P5_OFFICIAL_ADVANCEMENT = NOT_AUTHORIZED`:** Any actual import/integration of P5 (`parallel/p5-g01-storage-auth` = `72f23bf90bee5f4e4ff78526ad5ff6a1535b457b`) or P6/P7/P8 (`8_OF_8_BOUNDED`) remains deferred to authorized G01–G06 integration.

## 8. Reconciled CP03 Candidate Disposition (Section 11)
- **Scope Executed:** `ADDITIVE_EVIDENCE_ONLY` (2 new additive files under `docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/`: `129_D56_FINAL_CP03_CENTRAL_EVIDENCE_RECONCILIATION.md` and `129_D56_CONTROL_LEDGER_AND_INVENTORY.json`).
- **Production Source Changed:** `NONE` (`0` bytes changed).
- **Test Source Changed:** `NONE` (`0` bytes changed).
- **CP03 Candidate Status:** `RECONCILED_READY_FOR_CENTRAL_CP03_DECISION` (`CENTRAL_PROMOTION=DEFERRED`, `CP03_FINAL_ACCEPTANCE=OPEN_PENDING_FINAL_RECONCILIATION` awaiting General Central decision; zero self-promotion, zero CP04/F05/G01–G06 start).
