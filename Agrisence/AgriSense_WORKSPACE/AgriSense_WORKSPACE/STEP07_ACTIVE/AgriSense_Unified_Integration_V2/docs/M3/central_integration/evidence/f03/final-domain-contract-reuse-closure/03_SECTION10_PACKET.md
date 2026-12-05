# §10 packet — F03 final domain contract and reuse closure

```
CHECKPOINT=F03_FINAL_DOMAIN_CONTRACT_AND_REUSE_CLOSURE
ENTRY_HEAD=fc2ed7d91799c5da77c92ded48be2b08fc67c45e
ENTRY_TREE=ba6854bd94a4ce2709b913aa876700723eafda0e
ENTRY_PARENT=08a6824dabbe4a5124dc006dcd78afc222b2d8d2
ACTUAL_REMOTE_ENTRY=fc2ed7d91799c5da77c92ded48be2b08fc67c45e
  (verified by ls-remote on refs/heads/arena/b7904c38-agrisence before any change)

F01_ACTUAL_OWNED_ADMISSION_LIFETIME=YES (admit_owned holds the flock inspection->use->release)
F01_ACTUAL_CONCURRENT_ADMISSION_REFUSAL=YES (second admit_owned refused; holder still usable)
F01_SAME_COUNT_CONTENT_MUTATION_REFUSAL=YES (total typed digest; 3 previously-invisible rewrites now detected)
F01_CORRUPT_OR_INTERRUPTED_RECORD_DISPOSITION=REFUSED (corrupt != empty; interrupted needs reviewed recovery)
F01_CLEAN_RELEASE_REOPEN=YES (open transaction at close => interrupted, refuses reuse)

F02_IMMUTABLE_ISSUANCE_REBIND_REFUSAL=YES (same-content rebind under replacement authority refused)
F02_ORIGINAL_AUTHORITY_CONSERVATION=YES (snapshot tuple byte-identical after refusal)
F02_REPLACEMENT_AUTHORITY_DISPATCH_REFUSAL=YES (0 adapter calls, 0 domain operations)

F03_A_ACTUAL_SERVER_AUTHORIZATION_SOURCE=PumpSimulation.create_operation persisted record, re-read via .get()
F03_A_DURABLE_PREPARATION_INTENT=YES (f03_preparation_intent, committed before domain effect)
F03_A_EXACT_OPERATION_ID_VERSION_LINK=YES (domain sim-f03-* id + version, separate from F01 wire fields)
F03_A_ACTUAL_WIRE_RUNTIME_CORRESPONDENCE=YES (exact equality command == operation authority)
F03_A_LOST_RESPONSE_RESTART_NO_DUPLICATE=YES (deterministic event id; replay resolves same operation)

F03_B_ACTUAL_CONNECTED_STOP_TRANSITION=YES (simulated_running -> awaiting_confirmation)
F03_B_EXACT_TARGET_AND_SCOPE=YES (from the durable domain link, never "whichever is active")
F03_B_STALE_OR_FOREIGN_TARGET_REFUSAL=YES (unresolved/foreign/stale all refused, operation unmoved)
F03_B_DUPLICATE_STOP_RECONCILIATION=YES (one stop event, version unchanged on replay)

F03_C_PREPARED_RESIDUE_DISPOSITION=CANCELLED VIA ACCEPTED TRANSITION (command_created -> cancelled)
F03_C_ACTUAL_CANCEL_PRECONDITIONS=command_created|command_acknowledged only; possibly-started refused
F03_C_UNCERTAIN_OPERATION_CONSERVATION=YES (running operation NOT auto-disposed)
F03_C_WATER_LEDGER_CONSERVATION=preservation asserted as measured: reservation_ml released 150->0,
  reserved_dose_ml retained 150->150; F03 claims only what was observed
F03_C_RUNTIME_MISMATCH_NON_RETRYABLE=YES (asserted outside SAFE_RETRY_REASONS)

ACTUAL_REUSED_DOMAIN_APIS=create_operation, get, list_operations, transition (all pre-existing, unmodified)

EXACT_REMAINING_INTERFACE_BLOCKERS=
  R1 cancel leaves reserved_dose_ml set while releasing reservation_ml (domain accounting decision)
  R2 no expiry sweep for prepared-but-never-dispatched intents (needs reviewed reconciliation)
  R3 F02 transport authority integration (F04 obligation; F03 authority is simulation-only)
  R4 qualified runtime acceptance deferred; runtime-identity control SKIPS
  R5 no disposal path for possibly-sent/started operations (uncertainty intentionally retained)

FINAL_EXECUTABLE_HEAD=46c1e0ee79811c8fe35a147845918268c1d77d76
FINAL_EXECUTABLE_TREE=85bf80613e03595e7217377f686cecc81ff41d08
FINAL_EXECUTABLE_PARENT=c452cc7565fd1190848b8a4db0fb0b34badb2ed5
ACTUAL_REQUIRED_NODES=200 collected (40+17+68+75); 183 entry nodes, 0 missing; 17 new
ACTUAL_JUNIT_COUNTS=199 passed, 1 skipped, 0 failed, 0 errors
ACTUAL_MUTATIONS=7/7 killed (no collection error counted)
ACTUAL_PROCESS_EXITS=F03 0; F02 subset 0; mutation sweep 0
ACTUAL_DURABLE_POST_STATE=see durable_post_state.txt (active->released; prepared record 85.7; stop -> awaiting_confirmation)
RUNTIME_PRE_POST=IDENTICAL CPython 3.11.2 / SQLite 3.40.1 / OpenSSL 3.0.20 / zlib 1.2.13
QUALIFIED_RUNTIME_ACCEPTANCE=DEFERRED_UNLESS_ACTUALLY_QUALIFIED
ADDITIONAL_RUNTIME_RECONSTRUCTIONS=0
PREVIOUS_183_F03_RESULTS_CONSERVED=YES (183/183 node identities present, historical JUnit unmodified)
PREVIOUS_785_DEPENDENCY_RESULTS_CONSERVED=YES (785 passed, unchanged)
HISTORICAL_192_161_CONSERVATION=NOT RE-RUN; no F02-C or domain source changed
PROTECTED_REFERENCES=10/10 IDENTICAL (verified by ls-remote)
FROZEN_F02C_F01_B4=B4 3/3 blob IDs identical; 0 protected files modified
GUARDED_PUBLICATION=YES (non-permissive guard; fast-forward; exact paths; validated target; initial refusal on unlisted iot/f03_prepare.py honoured, not bypassed)
FULL_COMMITTED_ARTIFACT_VERIFICATION=15/15 artifacts verified against independently fetched committed objects at the evidence boundary; 0 mismatches; sizes and SHA-256 fixed in ARTIFACTS.md before comparison; manifest excluded from its own digest list
PUBLISHED_HEAD=d6ba8e94ea60291e1ac88942bed259bd4a9988d5
PUBLISHED_TREE=dd6f7dc17aeaa76df8bed75d4f8bca854356d6a7
ACTUAL_REMOTE_HEAD=d6ba8e94ea60291e1ac88942bed259bd4a9988d5
FINAL_WORKTREE_STATUS=CLEAN
F03_CONNECTED_FUNCTIONAL_ACCEPTANCE_RECOMMENDATION=RECOMMEND ACCEPTING the bounded scope: F01 lifetime ownership on the supported owned path, F02 bind-once issuance, F03-A preparation-before-issuance, F03-B connected stop by explicit domain target, F03-C prepared-residue cancel. Do NOT read this as full connected lifecycle acceptance: R1-R5 remain open and F03 authority is still simulation-only.
F04_REUSE_RECOMMENDATION=F04 may reuse: f03_prepare preparation pattern, the f03_preparation_intent correlation, bind-once issuance, and the stop/cancel adapters that call transition(). F04 must still supply real F02 transport authority (R3), resolve R1/R2/R5 disposition, satisfy A5 wrapper fail-closed and A6 strict reconciliation, and consume only an independently accepted immutable A7 handoff. Nothing here pre-authorizes F04 implementation.
F04_EXECUTABLE_IMPLEMENTATION=NOT_AUTHORIZED
REAL_DEVICE_DISPATCH=NOT_AUTHORIZED
PHYSICAL_OPERATION=NOT_AUTHORIZED
PRODUCTION_THRESHOLDS=NOT_AUTHORIZED
STATUS=F03_CONNECTED_FUNCTIONAL_SCOPE_CLOSED_WITH_EXACT_BLOCKERS; F04_EXECUTABLE_IMPLEMENTATION=NOT_AUTHORIZED
```

## Arithmetic correction carried by this packet

Entry composition is **40 + 17 + 68 + 58 = 183 collected** (182 passed, 1 skipped). The prior
packet's `40 + 17 + 67 + 58 = 182` understated the entry file by one; 68 is `test_f03_cp03_entry.py`
(67 passed + 1 skipped). Corrected additively here — the historical JUnit was not rewritten and
no population was re-run to fix the number.

## What is NOT claimed

- Not protection against a privileged or lock-ignoring writer; the E01 digest **detects**
  content change between admissions under the cooperating model.
- Not a complete E01/E02 consuming boundary in the sense of covering every caller: the
  supported connected path is `admit_owned`; `admit()` carries no connected authority.
- Not a complete E03 connected lifecycle: stop and cancel are closed for the states asserted,
  but there is no disposal path for possibly-sent or started operations (R5).
- Not F04 transport authority. The F03 authority relation remains a bounded simulation.
- No cross-database atomicity between F03's ledger and the domain store.
