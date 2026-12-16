# D60-R5 Impact-Based Requalification, Noninterference, & 20-Nonpass / P5 Reconciliation

- **Directive:** `DIRECTIVE 60-R5` (`DECISION_ID=F05_D60_R5_FINAL_BLOCKER_CLOSURE_01`, `CHECKPOINT=F05_IOT_INTEGRATION_GATE`)
- **CP01 Source Commit (`arena/803721a2-agrisence`):** `d4c3393cab4674fc661c9bb9269dfe9287ea0a25`
- **Qualified Runtime Identity (Reused Without Rebuilding):** `/home/user/p1-runtime-d60r4a` (`Python 3.12.12`), `/home/user/p1-broker-d60r4a` (`mosquitto 2.0.23` + `f04_identity_forward.so`), `/home/user/p1-evidence-d60r4a` (`C13=1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0`)

## 1. Reverse-Dependency Scope of `iot/f03_clock.py` (`25f3c328...`)

`grep -rn "f03_clock" iot/ services/ scripts/ tests/` establishes that ONLY **six** production modules consume `iot/f03_clock.py`:
- `iot/f03_inbox.py`
- `iot/f03_ledger.py`
- `iot/f03_outbox.py`
- `iot/f03_reconciliation.py`
- `iot/f04_gateway.py`
- `services/pump_simulation.py`

All `F01`, `F02`, `M3 Real Models`, `Persistence`, and `Database Isolation` production modules have **zero** imports or runtime calls into `iot/f03_clock.py` and remain byte-unchanged since D60-R4.

## 2. Fresh D60-R5 Executed Qualification Matrix (Python `3.12.12`, `CP01` Source `d4c3393c...`)

| Batch | JUnit Receipt | SHA-256 | Passed | Failed | Skipped | Notes |
| --- | --- | --- | ---: | ---: | ---: | --- |
| `HW01`–`HW14` Baseline (vs `78d23963` / `9c2bd55f`) | `junit-d60r5-high-water-baseline-failure.xml` | `878c3adf...` | 12 | 9 | 0 | Authentic pre-fix SQLite failure proof (`HW02,HW03,HW05,HW06,HW08,HW10,HW11,HW13,HW14`) |
| `HW01`–`HW14` Post-Fix (`iot/f03_clock.py` `25f3c328`) | `junit-d60r5-high-water-post-fix.xml` | `c1de4f2c...` | **21** | **0** | **0** | Real SQLite DBs (`1.15s`) |
| A5 Pin Baseline (vs `50c90b92`) | `junit-d60r5-a5-reuse-predicates-baseline-failure.xml` | `9e062642...` | 8 | 2 | 0 | Pre-amendment pin failure proof |
| A5 Pin Post-Fix (`tests/test_f04_reuse_predicates.py` `0cdb2c28`) | `junit-d60r5-a5-reuse-predicates-post-fix.xml` | `f6028aa6...` | **11** | **0** | **0** | Retains original 2 test names + D60-R4 1-nibble drift discriminator |
| `A06` Mandatory 10-Node Live Binding | `junit-d60r5-a06-10of10.xml` | `c0239161...` | **10** | **0** | **0** | `test_A06_runtime_identity_is_the_qualified_one` + `test_f04_d40_a06_binding.py` (`90.12s`, `C13=1d320717...`) |
| `F05` Bounded Integration Campaign (`F05-01`–`F05-04`) | `junit-d60r5-f05-integrated-campaign.xml` | `92045b04...` | **5** | **0** | **0** | Whole-second (`microsecond=0`) + fractional-second (`microsecond=123456`), live mTLS broker (`77.76s`) |
| `CLOCK01`–`CLOCK12` Discriminators | `junit-d60r5-clock-discriminators.xml` | `190d7a2e...` | **18** | **0** | **0** | `0.89s` |
| `F03 CP03 Entry` (incl. `F02-C` `fee52a1a` verification) | `junit-d60r5-f03-cp03-entry.xml` | `7de32e38...` | **68** | **0** | **0** | `69.65s` |
| `D60R5-IMP-F03` (`10` F03 suites) | `junit-d60r5-impact-f03-suites.xml` | `f9180b61...` | **202** | **0** | **0** | `13.39s` |
| `D60R5-IMP-F04-CLOCK-STOP-OWNER` (`clock`, `stop_*`, `owner_*`, `gateway`, `pump_*`, `connected_lifecycle`, `normal_receiver_reconcile`, `d52`, `d53`, `d58`, `d59`) | `junit-d60r5-impact-f04-clock-stop-owner.xml` | `38c10de9...` | **235** | **0** | **0** | `660.68s`, `STRAY_MOSQUITTO=0` |
| `D60R5-IMP-M3-D50-D36` (`m3_d_*`, `m3_e_*`, `core_lifecycle_unified`, `d50_actual_review`, `d36_stop_exact_provenance`) | `junit-d60r5-impact-m3-d50-d36.xml` | `7e8cdbc0...` | **798** | **0** | **0** | `66.05s` |
| `D60R5-IMP-RECON` (`test_f04_domain_reconciliation.py`) | `junit-d60r5-impact-domain-reconciliation.xml` | `c737cf34...` | **44** | **0** | **0** | `1077.93s`, `STRAY_MOSQUITTO=0` |
| `D60R5-IMP-F04-REMAINING` (`authority`, `d37`, `d38`, `d43`, `d44`, `d54`, `d58_cam`, `dual_window`, `durable_issuance`, `lifecycle_corrections`, `op_evidence`, `recovery_cursor`, `restart_recovery`, `transport_outcome_07`, `window_connected`, `a06`) | `junit-d60r5-impact-f04-remaining.xml` | `ba656d55...` | **220** | **0** | **0** | `542.27s`, `STRAY_MOSQUITTO=0` |
| `B07-R14` Matrix (`test_f03_b07_matrix.py`) | `junit-d60r5-b07-matrix.xml` | `f87feafe...` | 16 | 1 | 0 | `test_B07_R14_no_actuation_or_network_symbol_exists` (`14` vs `12` `iot/f03_*.py`, unchanged) |
| `D36` Canonical Env (`test_f04_d36_canonical_environment.py`) | `junit-d60r5-d36-canonical-env.xml` | `1fbae0be...` | 0 | 1 | 0 | `OPEN_D60R4A_PATH_DELTA` (`/home/user/p1-runtime-d60r4a` vs `p1-runtime-f2b79f45`) |
| `D38` QoS Repeated (`test_f04_d38_qos_repeated.py`) | `junit-d60r5-d38-qos-repeated.xml` | `ca2f1edf...` | 11 | 4 | 0 | `4` intentional negative defect-reproduction probes (`DID NOT RAISE AssertionError`, `177.09s`, `STRAY_MOSQUITTO=0`) |

**Fresh D60-R5 Passed Functional Nodes (`0` failures, `0` skips across all active functional batches):** `21 + 11 + 10 + 5 + 18 + 68 + 202 + 235 + 798 + 44 + 220 = 1,632` unique/re-executed test executions (`0` skips, `STRAY_MOSQUITTO=0`, `PYCACHE_COUNT=0`).

## 3. Reused Historical Receipts & Explicit Noninterference Proofs

Per **DIRECTIVE 60-R5 §6**, all `9,427` historical tests were NOT re-run because the only production code change since D60-R4 is `iot/f03_clock.py` (`25f3c328...`), and the following D60-R4 receipts have **zero** runtime/import dependency on `iot/f03_clock.py` and **zero** modification to any inspected target file:

| Reused D60-R4 Receipt | Result | Noninterference Basis |
| --- | --- | --- |
| `junit-d60r4-f01-conformance.xml` (`6d83acc7...`) | `552/552 PASSED` | `iot/f01_contracts.py` untouched (`33b3d633...`), `tests/fixtures/f01_e2r1/positive.json` untouched (`116edfbb...`), `0` imports of `iot.f03_clock`. |
| `junit-d60r4-m3-real-models.xml` (`cbc1f3c8...`) | `34/34 PASSED` | `tests_disease` & ML model modules untouched, `0` imports of `iot.f03_clock`, same `p1-runtime-d60r4a` native GL/EGL libs (`C13=1d320717...`). |
| `junit-d60r4-impact-p1-weather-rule4.xml` | `51/51 PASSED` | `iot/f03_clock.py` is not imported by Rule 4 weather simulation modules. |
| `junit-d60r4-impact-f02-suites.xml` | `2,936/2,936 PASSED` | `iot/f02*` (`f02_ingest.py=8d42790c...`, `f02_sessions.py=bcead1bf...`, `f02c_read.py=bd49046c...`) untouched, `0` imports of `iot.f03_clock`. |
| `junit-d60r4-r25-global-inventory.xml` | `13/19` (`6` failed) | `OPEN_BOUNDED_REQUIREMENT`; `iot/f03_clock.py` neither adds callsites nor alters G01/G02 inventory. |
| `junit-d60r4-test-persistence.xml` | `6/6 PASSED` | `services/persistence.py` untouched (`2a8e6fbb...`), `0` imports of `iot.f03_clock`. |
| `junit-d60r4-f02-db-isolation-plugin.xml` | `8/8 PASSED` | `tests/test_f02_b3_2_database_isolation.py` has `0` dependency on `iot.f03_clock`. |
| `junit-d60r4-f02-b4-ingest.xml` | `41/41 PASSED` | `tests/test_f02_b4_ingest.py` has `0` dependency on `iot.f03_clock`; clean checkout still contains no `data/agrisense_state.sqlite3`. |
| `junit-d60r4-missing-ultralytics-refusal.xml` | `1/1 PASSED` | `tests_disease/test_integration_contracts.py` has `0` dependency on `iot.f03_clock`. |

## 4. Exact Reconciliation of All 6 P5 Shared Obligations & 20 Original Nonpasses

### 4.1 Six P5 Shared Obligations
1. `P5_NO_PRODUCTION_RUNTIME`: `BOUNDED_SOFTWARE_SIMULATION_NO_PHYSICAL_HARDWARE` (`0` production operation, `0` physical actuation).
2. `P5_REAL_MODELS_GL`: `34/34 PASSED` (`junit-d60r4-m3-real-models.xml`, noninterference verified on unchanged `C13=1d320717...`).
3. `P5_CONFORMANCE_EMBEDDED`: `552/552 PASSED` (`junit-d60r4-f01-conformance.xml`, frozen `iot/f01_contracts.py=33b3d633...` untouched) + `5/5 PASSED` connected F05 campaign (`junit-d60r5-f05-integrated-campaign.xml`).
4. `P5_TARGET_LANGUAGE_PENDING`: `TARGET_LANGUAGE_INTEROPERABILITY=PENDING` (`P5_ACTUAL_IMPORT=PENDING`).
5. `P5_PHYSICAL_QUALIFICATION_PENDING`: `PHYSICAL_DEVICE_QUALIFICATION=PENDING`.
6. `P5_GOVERNANCE_GATES_PRESERVED`: `A6_INT_01`, `B23`, `A5_R1_Q02`, `OWNER_ACCOUNTING_COST_RESIDUAL`, `P1_TO_P8=8_OF_8_BOUNDED`, `P5_ACTUAL_IMPORT=PENDING`, `R25_GLOBAL_INVENTORY=OPEN`, `C4_2_NIGHT_POLICY=OPEN`, `RT02`, `A2`, `A4`, `A7` all preserved (`F04_PRIOR_ACCEPTANCE=PRESERVED`, `F05_ACCEPTED=FALSE`, `CENTRAL_PROMOTION=DEFERRED`, `SUCCESSOR_ACTIVATION=NOT_YET`).

### 4.2 20 Original D60-R3 Nonpass Reconciliation
- **`8` Cleared (`0` skips remaining):** `tests/test_persistence.py` (`6/6`), `test_f02_b3_2_database_isolation.py` (`8/8`), `test_f02_b4_ingest.py` (`41/41`), `test_A06_accepted_f02c_source_is_unchanged` (`68/68` fresh in `junit-d60r5-f03-cp03-entry.xml`), `test_missing_ultralytics_never_silent_classifier_fallback` (`1/1`).
- **`12` Preserved Non-Blocking Items:** `R25` (`6` open bounded requirement), `D38` (`4` intentional negative defect-reproduction probes re-verified fresh in `junit-d60r5-d38-qos-repeated.xml`), `D36` (`1` `OPEN_D60R4A_PATH_DELTA` re-verified fresh in `junit-d60r5-d36-canonical-env.xml`), `B07-R14` (`1` `14` vs `12` F03 module inventory re-verified fresh in `junit-d60r5-b07-matrix.xml`).

## 5. Central Disposition Closures Achieved Under D60-R5

| Prior D60-R4 Open Disposition | D60-R5 Status | Evidence |
| --- | --- | --- |
| `ADDITIONAL_SCOPE_F03_CLOCK_SQL_TEXT_LE` (`iot/f03_clock.py`) | **CLOSED** | Minimal CAS + `rowcount == 1` + post-state + metadata-row fail-closed fix (`25f3c328...`), `HW01`–`HW14` (`9/21` pre-fix fail -> `21/21` post-fix pass). |
| `A5_PIN_GOVERNANCE_AMENDMENT_IOT_F03_CONTRACTS` (`tests/test_f04_reuse_predicates.py`) | **CLOSED** | Bounded D60-R4 full-SHA ledger (`7276cc8e...` -> `2bec8ce4...`) preserving CP02/D1/OE/D55 pins verbatim (`2/10` pre-fix fail -> `11/11` post-fix pass). |
| `D36_RUNTIME_PREFIX_DELTA` | **OPEN (Non-Blocking)** | `/home/user/p1-runtime-d60r4a` vs `/home/user/p1-runtime-f2b79f45`. |
| `R25_GLOBAL_INVENTORY_DRIFT` | **OPEN (Non-Blocking)** | `6/19 OPEN_BOUNDED_REQUIREMENT`. |
| `B07_R14_F03_MODULE_COUNT` | **OPEN (Non-Blocking)** | `14` vs `12` `iot/f03_*.py` (`f03_owned_recovery*.py`, bounded OpenSSL Ed25519 verification). |
