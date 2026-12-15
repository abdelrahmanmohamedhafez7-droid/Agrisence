# D52-B/C — Actual Durable Coupled F02/F03 Recovery & Restart Qualification

- **Checkpoint / Lane**: `F04_CP03_OWNER_AUTHORIZATION_IMPLEMENTATION` on execution branch `arena/803721a2-agrisence`
- **Increments**: `F04_D52_COUPLED_DURABLE_RECOVERY_01` (D52-B) & D52-C qualification
- **Parent Commit (D52-A)**: `3380a83f300040b51a66694d5d5b5d2618dcd8d8` (exact D51 A06 runtime rebinding, `10 passed, 0 skipped`)
- **Protected Unchanged Anchors**:
  - Central HEAD (`arena/b7904c38-agrisence`): `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
  - `main`: `d80f903eb4d980c8e21d64447c31fc904f860a86`
  - Frozen F01 contract (`iot/f01_contracts.py`): blob `33b3d6330de56f6df14e97790a25e30c21a0f45f`
  - Preserved D49 failure receipt (`junit-d49-actual-recovery-initial.xml`): blob `1bdbfb0b2d9dbe0d8ae64c0886c235a207f15863`
  - Preserved D39 export (`d39-p1-r7f-export/`): `1120` files unchanged
  - Published D51 export (`d51-p1-r7f-export/`): `1054` total (`1052` manifest) files unchanged
  - Preserved D48 sender candidate archive (`d49-d48-sender-candidate-preservation.tar.gz`): SHA256 `a119c0e04a68838573b4bac370d848b6c994d2d6261b9022387f6b38eec364be` (`22/22` dirty candidate files bit-for-bit intact, NOT staged or activated as accepted runtime)

---

## 1. D52-B Architectural Summary & 15-Step Durable Protocol

Implemented across three source modules without altering frozen F01 contracts, F02 authority/provenance rules, owner accounting semantics, unsupported populated domain refusal, or the read-only `verify_coupled_review_signature` contract (`authorization_consumed=False`, `recovery_permitted=False`):

1. **`iot/f03_schema.py`** (SHA256 `e16cf839e3e3e01f27fd5e02fd64c6704632536c40f896d7c3b7dad4410a9f3e`):
   - Added `RECOVERY_GUARD = 'f03-recovery-guard.json'` alongside `OWNERSHIP_RECORD = 'f03-ownership.json'` and `RECOVERY_JOURNAL = 'f03-recovery-journal.json'`.
   - Added `'recovered'` to `_OWNERSHIP_STATES` with mandatory explicit reviewed-recovery provenance (`provenance='reviewed_coupled_recovery'`, `prior_holder_interrupted=True`, `recovery_journal_tail`, `coupled_recovery`).
   - Added private atomic JSON persistence (`_write_private_json_file`: `0o600`, `fsync`, `os.replace`, parent directory `fsync`; strict ownership/nlink/non-symlink checks on `_read_private_json_file`).
   - Updated `_write_ownership_record` to use private atomic `0o600` + `fsync` + `os.replace` + directory `fsync` and preserve `coupled_recovery` history across ordinary `admit_owned` / `AdmittedLedger.close` transitions.
   - Added `_assert_coupled_recovery_peer` inside `admit_owned`: whenever a coupled recovery guard, `coupled_recovery` binding, or `state='recovered'` is present, F03 admission requires a complete authoritative `f03-recovery-journal.json`, matching `f03-recovery-guard.json` (`phase='baseline_published'`), matching peer `.f02-recovery-guard.json` (`phase='baseline_published'`), matching peer `.f02-provision.json` (`coupled_recovery` + `managed_runtime.state='recovered'` at exact `rec_gen` or `'clean'`/`'active'` at `generation > rec_gen`), and exact peer F02 file identity.

2. **`iot/f02_database.py`** (SHA256 `01e42f16893bfdf92caf144f42f1ad105feaa45a649d532315dfba16d7f04268`):
   - Added `RECOVERY_GUARD = '.f02-recovery-guard.json'` and guarded `_check_empty_destination` against pre-existing recovery guards.
   - Added `_verify_f02_coupled_recovery` wired into `_reopen_locked`: requires matching F02 guard (`phase='baseline_published'`), `coupled_recovery` binding, complete authoritative peer `f03-recovery-journal.json`, matching peer `f03-recovery-guard.json` (`phase='baseline_published'`), peer F03 ledger `[dev, ino]` identity, peer `f03-ownership.json` (`state in ('recovered','active','released')`, exact `f03_fingerprint` while `'recovered'`), and F02 `managed_runtime` (`state='recovered'` at exact `rec_gen` + `published_fingerprint == baseline.f02_published_fingerprint`, or `state='clean'` at `generation > rec_gen`).
   - Supports both ordinary reopen orders (`F03 -> F02` and `F02 -> F03`) without cross-lock deadlock.

3. **`iot/f03_owned_recovery.py`** (SHA256 `482900578de4a998b60c6a1159b84c9dc511f44feb26de2c3024cdbcbcb72759`):
   - Extended `RecoveryExclusion(..., external_artifacts=None, hold_external=False)` to hold sorted external device SQLite `BEGIN IMMEDIATE` + `query_only=ON` exclusions across the full review-to-commit window alongside F03 ownership flock + `BEGIN IMMEDIATE`, F02 `sandbox_startup_lock` + `BEGIN IMMEDIATE`, and Owner SQLite `BEGIN IMMEDIATE`, plus broker artifact snapshot verification (`_assert_external_unchanged`).
   - Added `_checkpoint_and_fingerprint_f02`: under held F02 exclusion and D48 protected writer boundary, records pre-checkpoint `_review_database` + `iterdump` SHA256, rolls back the read transaction, runs `PRAGMA query_only=OFF` + `PRAGMA wal_checkpoint(TRUNCATE)` verifying `(0, log, log)`, closes the handle, verifies `_readonly_f02` (+ F02-C extension if present) + `_fingerprint` (rejecting any remaining sidecars), and verifies post-checkpoint `_review_database` + `iterdump` SHA256 logical conservation.
   - Split `_verify_coupled_review_signature_internal` while keeping public `verify_coupled_review_signature` strictly read-only (`authorization_consumed=False`, `recovery_permitted=False`).
   - Implemented `execute_coupled_recovery(binding, authorization, *, timeout_s=0.5, _clock=None, _fail_at=None, _stage_hook=None)` executing the 15-step sequence:
     1. Validate `SupervisedRecoveryBinding` and confirmed sender death (`pidfd`).
     2. Acquire complete exclusion across F03, F02, Owner, all declared external device stores, and broker artifacts (`hold_external=True`).
     3. Re-verify sender death, prior recovery journal completeness (`complete`), prior guard consistency, and permanent one-use `authorization_id` non-consumption.
     4. Re-run fresh authoritative coupled review and Ed25519 signature verification directly under held exclusion (refusing any detached caller-supplied verifier result).
     5. Re-verify non-expiration (`now < expires`) immediately before Step 7 durable intent under held exclusion (`_clock`), and re-verify external artifacts unchanged.
     6. Durably persist incomplete intent in `f03-recovery-journal.json` (`phase='intent'`, `fsync` + dir `fsync`).
     7. Establish fail-closed coupled guards (`phase='in_progress'`) in F03 (`f03-recovery-guard.json`) and F02 (`.f02-recovery-guard.json`).
     8. Execute actual F02 WAL checkpoint + physical fingerprint + logical conservation proof via `_checkpoint_and_fingerprint_f02`.
     9. Compute deterministic coupled baseline (`baseline_sha256`) and chained journal entry (`entry_sha256`, linking `previous_sha256`).
     10. Publish reviewed F02 baseline (`.f02-provision.json` with `managed_runtime.state='recovered'`, original `generation`, `provenance`, `lifecycle`, chained `coupled_recovery` history) and update `.f02-recovery-guard.json` (`phase='baseline_published'`).
     11. Publish reviewed F03 baseline (`f03-ownership.json` with `state='recovered'`, `prior_holder_interrupted=True`, `provenance='reviewed_coupled_recovery'`, `recovery_journal_tail`, chained `coupled_recovery` history) and update `f03-recovery-guard.json` (`phase='baseline_published'`).
     12. Re-verify all coupled bindings, file identities, and external store invariants before final completion.
     13. Durably commit single authoritative completion decision & authorization consumption in `f03-recovery-journal.json` (`phase='complete'`, `entries = prior_entries + [entry]`).
     14. Release exclusion cleanly and return structured completion receipt.

   *Honesty note on atomicity*: multi-file updates across F03 and F02 are explicitly NOT claimed atomic; instead, fail-closed coupled guards in both stores plus the single authoritative `phase='complete'` publication in `f03-recovery-journal.json` guarantee that process death at any intermediate point blocks ordinary admission on both F02 and F03 and refuses automatic takeover.

---

## 2. D52-C Live Runtime & Clean-Source Verification Results

### 2.1 Connected Live D51 Runtime Campaign (Overlay Qualification)
- **Interpreter / Runtime**: `/home/user/p1-runtime-d51/venv/bin/python` (Python 3.12.12, Mosquitto 2.0.23, `f04_identity_forward.so`)
- **JUnit Receipt**: `junit-d52bc-coupled-recovery-verified.xml` (SHA256 `c61b252ee622999bbe877bd7021f410bf776beacfecdd3e715424626b5113739`)
- **Result**: **`129 passed, 0 failed, 0 skipped` in `133.23s`** (including D52-A A06 binding campaign `10/10` + F02 B1/B2/D48 + F03 D43/D44/D45/D50 + D52 standalone guard suite `14/14` + D51 read-only review `5/5` + D52 durable coupled recovery & SIGKILL suite `10/10`).

### 2.2 Isolated Clean Committed+Deliverable Source Campaign (Zero Dirty D48 Sender Candidate Files)
- **Export Method**: `git archive HEAD` + ONLY the 5 D52-B/C files (`iot/f03_schema.py`, `iot/f02_database.py`, `iot/f03_owned_recovery.py`, `tests/test_f03_d52_coupled_guard_standalone.py`, `tests/test_f04_d52_durable_coupled_recovery.py`), asserting `iot/f04_gateway_supervision.py`, `iot/f04_supervised_gateway.py`, and `tests/f04_d44_connected_support.py` are absent.
- **JUnit Receipt**: `junit-d52bc-isolated-clean-source-verified.xml` (SHA256 `3d8dd064e695d07ce503480b3c270f7cd827269ac7cecf29e5af03e907221cbd`)
- **Result**: **`114 passed, 0 failed, 2 skipped` in `47.95s`** (the 2 skips are strictly `pytest.importorskip("iot.f04_gateway_supervision")` in `test_f04_d50_actual_review.py` and `test_f04_d52_durable_coupled_recovery.py`).

### 2.3 Detailed Qualification Coverage Matrix

| Qualification Area | Test Suite / Node | Observed Proof |
|---|---|---|
| Positive unresolved recovery, ordinary F02/F03 reopen, replacement supervised gateway restart & chained 2nd recovery | `test_f04_d52_durable_coupled_recovery.py::test_d52_positive_coupled_recovery_restart_and_audit_chain` | Killed seccomp `GatewayProcess` leaving real `CLAIMED` / `sent_at_utc IS NULL` outbox reservation + Owner `150.0 mL` reservation + Device `running`. Refused ordinary F02/F03 opens. Verified read-only verifier stayed non-consuming/non-permitting. Executed `execute_coupled_recovery` -> `recovery_completed=True`, `authorization_consumed=True`, explicit `recovered` provenance, zero F02 sidecars, 100% 4-store conservation. Verified permanent replay refusal. Verified ordinary `reopen`/`ManagedSimulation` (generation `g -> g+1`, `coupled_recovery` preserved) and `admit_owned` (history preserved). Started actual replacement `GatewayProcess` on live Mosquitto 2.0.23 with distinct `client_id='d52-supervised-replacement-1'` + `clean_start=True` (MQTT 5 session separation); observed `BROKER_SUBSCRIPTIONS_READY`, real `ContinuousRuntime` loops (`f03_ledger_meta.trusted_high_water_utc` monotonic advance), clean exit code `0`, `downlink_frames == []` on passive MQTT wire observer (zero automatic application resend / zero false confirmation), 100% business & unresolved-send conservation. Executed 2nd interruption + chained 2nd recovery (`len(entries)==2`, `previous_sha256` link, 1st `authorization_id` still refused). |
| Confirmed lifecycle + real non-empty F02 WAL checkpoint via D48 boundary | `test_f04_d52_durable_coupled_recovery.py::test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint` | Real `RUN -> STOP -> 140.0 mL` confirmed lifecycle + real live MQTT `telemetry_frame` ingested via `GatewayProcess` -> `SimulationExecutor.submit_ingest`, proving `f02-simulation.sqlite3-wal` `st_size > 0` before `SIGKILL`. `execute_coupled_recovery` achieved `CONSISTENT_CONFIRMED_STATE`, truncated & removed `-wal`/`-shm` via D48 boundary, conserved `iot_event` row `d52-wal-tel-1` + all 4 stores 100%, and admitted ordinary F02 & F03 reopen. |
| Standalone F02/F03 peer guard & dual admission order controls | `test_f03_d52_coupled_guard_standalone.py` (14 tests) | Untrusted caller input refusal; both reopen orders (`F03->F02` and `F02->F03`) preserving audit history; 12 negative controls (incomplete/missing journal, incomplete/missing F02/F03 guards, symlinked guard, `0o644` guard, contradictory F02/F03 baselines, missing `coupled_recovery` fields) all refused on BOTH F02 and F03. |
| OWN-R01–R16, pre-intent expiration & 5-process concurrent writer exclusion | `test_f04_d52_durable_coupled_recovery.py::test_d52_negative_controls_expiration_and_concurrent_writer_exclusion` | Refused missing/malformed auth, forged signature, wrong trusted authority, expired auth, **post-review / pre-intent expiration** (`_clock` advancing after signature check and before Step 7 intent -> zero files written), wrong assignment, live sender, mutated owner state between review & execution, concurrent device writer before recovery, and 5 simultaneous real subprocess writers during held exclusion (`after_both_guards`: rival device writer, rival owner writer, D48 direct `GreenhouseStore` F02 writer, rival F03 recovery lock, rival F02 `ManagedSimulation`) all refused with exit code `1` while recovery completed cleanly. |
| Real kernel `SIGKILL` interruption at all 7 irreversible durable boundaries | `test_f04_d52_durable_coupled_recovery.py::test_d52_sigkill_interruption_at_durable_boundary` (7 parametrized `os.fork()` + `SIGKILL` runs) | `after_intent`, `after_f03_guard`, `after_both_guards`, `after_f02_baseline`, `after_f03_baseline`, `before_final_completion`: child terminated by kernel `SIGKILL`, 100% 4-store logical conservation, ordinary F02 `reopen`/`ManagedSimulation` REFUSED, ordinary F03 `admit_owned` REFUSED, blind `execute_coupled_recovery` REFUSED (no automatic takeover). `after_completion`: child terminated by kernel `SIGKILL`, zero F02 sidecars, 100% 4-store conservation, ordinary F02 & F03 reopen SUCCEEDED, replay of consumed `authorization_id` REFUSED. |

---

## 3. Deliverable Inventory (D52-B/C Commit Scope)

| File | SHA256 |
|---|---|
| `iot/f03_schema.py` | `e16cf839e3e3e01f27fd5e02fd64c6704632536c40f896d7c3b7dad4410a9f3e` |
| `iot/f02_database.py` | `01e42f16893bfdf92caf144f42f1ad105feaa45a649d532315dfba16d7f04268` |
| `iot/f03_owned_recovery.py` | `482900578de4a998b60c6a1159b84c9dc511f44feb26de2c3024cdbcbcb72759` |
| `tests/test_f03_d52_coupled_guard_standalone.py` | `d3eff202b77a576255e473f715161bdfc5407c9ae5e786ad4a07be7a32edf39c` |
| `tests/test_f04_d52_durable_coupled_recovery.py` | `a04ead8037bd0afb7b9c2fed11b657d415a2e63d4aebb4c63c9e07f2ec291f14` |
| `docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/junit-d52bc-coupled-recovery-verified.xml` | `c61b252ee622999bbe877bd7021f410bf776beacfecdd3e715424626b5113739` |
| `docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/junit-d52bc-isolated-clean-source-verified.xml` | `3d8dd064e695d07ce503480b3c270f7cd827269ac7cecf29e5af03e907221cbd` |
| `docs/M3/central_integration/evidence/f04/cp03-continuous-device-lifecycle/120_D52BC_DURABLE_COUPLED_RECOVERY_AND_RESTART_QUALIFICATION.md` | (this document) |

---

## 4. Explicit Non-Claims & Deferred Obligations Ledger

The following obligations remain **EXPLICITLY OPEN** and are NOT claimed closed by Directive 52:
- Experimental D48 sender candidate (`22/22` preserved dirty files) remains unactivated and unstaged; replacement gateway restart proved qualified MQTT 5 session separation (`client_id` distinct + `clean_start=True`) and zero automatic application resend in the isolated gateway qualification context, while full replacement-session safety qualification remains OPEN.
- Unresolved QoS 1 preservation campaign, `SUP01–SUP15`, `H01–H10`, `SHT01–SHT12`, `W01–W10`, `Q01–Q12`.
- Final wire campaign (10 early + 10 late PUBACK losses, 6 repetitions, `140 mL`, causal wire mutation).
- Connected stress campaign (`10000` commands, `5000` RUN + `5000` STOP receipts; caps `10/64/64/10`).
- `OWNER_ACCOUNTING_COST_RESIDUAL=OPEN`, `HIST-382`.
- Final integrated A06, disjoint full regression, CP03 acceptance, F04/F05 acceptance, CP04 execution, Central promotion, and physical actuation / production deployment claims.
