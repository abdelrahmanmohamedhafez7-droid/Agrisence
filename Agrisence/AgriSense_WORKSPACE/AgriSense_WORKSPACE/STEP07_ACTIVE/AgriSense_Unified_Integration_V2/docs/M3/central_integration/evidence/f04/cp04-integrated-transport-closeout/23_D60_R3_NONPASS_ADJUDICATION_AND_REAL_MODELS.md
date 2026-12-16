# D60-R3 Full Regression Nonpass Adjudication, Script Verification, and Native GL Real-Model Qualification

- **Decision ID:** `F05_D60_R3_EXACT_RUNTIME_REBIND_01`
- **Authorization:** `EXACT_D60R2_REPLACEMENT_RUNTIME_ONLY`
- **Checkpoint:** `F05_IOT_INTEGRATION_GATE` (`F05_ACCEPTED=FALSE`, `F04_ACCEPTED=TRUE`, `CENTRAL_PROMOTION=DEFERRED`)
- **Runtime Identity (`C13`):** `776c08005688841cf93d44dd8f023c27db8e0e01abf171eac6e1743ff35564ec` (`/home/user/p1-runtime-d60r2`, `/home/user/p1-broker-d60r2`, `/home/user/p1-evidence-d60r2`)
- **Production Subject (`iot/f04_domain_reconciliation.py`):** blob `239c048a875497b7d5ad54f37881a841d22a007a`, sha256 `386de3436fee8714f186b41096199d5ad5f1d465fb0a0b9b381d6537812eb3eb` (unmodified)

## 1. Full Regression Aggregate Accounting (All 49 Planned Batches)

All `49` batches in `19_D60_FINAL_REGRESSION_PROGRESS.json` executed serially under `/home/user/p1-runtime-d60r2/venv/bin/python -B` (`PYTHONDONTWRITEBYTECODE=1`), exact `LD_LIBRARY_PATH`, exact Mosquitto/plugin/Paho runtime, and `22_D60_R3_COLLECTED_NODE_MANIFEST.json`:

- **Total Batches Completed:** `49 / 49` (`42` `PASSED`, `7` `COMPLETED_WITH_NONPASS`)
- **Collected & Executed Unique Pytest Nodes:** `9,427` (`0` duplicate testcase keys across all `49` JUnit XMLs)
- **Initial 49-Batch Execution Totals:** `9,407 passed`, `18 failures`, `0 errors`, `2 skipped`
- **Zero-Node Script-Style `tests/test_*.py` Suites Executed Directly (`python -B`):** `9 / 9 passed` (`rc=0`)
- **Additive Harness/Fixture Re-Verifications (Initial Failure XMLs Preserved Untouched):** `14 / 14 passed` (`8/8` DB isolation under `-p pytest_db_isolation`, `6/6` persistence after bounded relative test-date fixture update)
- **Stray Processes After Campaign:** `0` (`pgrep -af "[m]osquitto|[p]ytest"` empty)

## 2. Historical & D60-R3 Nonpass Adjudications (§10)

### 2.1 `NON_F04_R25_GLOBAL_INVENTORY` (`13/19` passed, `6` failed) — Preserved
- **JUnit:** `junit-d60r2-r25-global-inventory.xml`
- **Failures (`6`):** `test_g01_g02_global_gate_is_conditional_and_accepts_complete_inputs`, `test_g01_g02_global_gate_rejects_identity_and_source_inventory_mutations`, `test_g01_g02_global_gate_requires_child_and_generator_prerequisites`, `test_guard_callsite_inventory_matches_independent_source_transcription`, `test_condition_source_callsite_and_proof_references_resolve`, `test_g01_g02_candidate_source_adoption_is_separate_and_fail_closed`.
- **Adjudication:** `OPEN_BOUNDED_REQUIREMENT` (expected R25 G01/G02 downstream `services/pump_simulation.py` digest drift and guard callsite inventory mismatch; strictly preserved untouched).

### 2.2 `F04_ORD_02` — `D38` Negative Probes (`4` failed) & `D36` Path Check (`1` failed) — Preserved
- **JUnit:** `junit-d60r2-f04-ord-02.xml` (`73/78` passed)
- **`D38` (`4` failures):** `tests.test_f04_d38_qos_repeated::test_qos_control_fault_before_publish_return_reproduces_wire_dup_false[0..3]` (`Failed: DID NOT RAISE AssertionError`). These are the `4` intentional negative defect-reproduction probes verifying the Paho/Mosquitto QoS `DUP` fix holds; strictly preserved.
- **`D36` (`1` failure):** `tests.test_f04_d36_canonical_environment::test_d36_canonical_composite_environment` compares the live `python3.12` path (`/home/user/p1-runtime-d60r2/python312/bin/python3.12`) against historical literal `/home/user/p1-runtime-f2b79f45/python312/bin/python3.12`. Preserved as expected runtime-prefix delta (`OPEN_D60R2_PATH_DELTA`).

### 2.3 `B07-R14` (`NON_F04_B07_MATRIX_AND_PERSISTENCE`) — Preserved Baseline Failure + Bounded AST/Call-Path Proof
- **Initial JUnit (Preserved):** `junit-d60r2-b07-persistence.xml` (`21/23` passed)
- **Failure:** `tests.test_f03_b07_matrix::test_B07_R14_no_actuation_or_network_symbol_exists` fails at line `601` (`assert {m.name for m in modules} == expected`) because F04 added `iot/f03_owned_recovery.py` and `iot/f03_owned_recovery_inspection.py` (`14` `iot/f03_*.py` files vs pinned `12`).
- **Adjudication & AST/Regex Proof (No broad subprocess exception, no F03 inventory repin, no production change):**
  - `13` of `14` `iot/f03_*.py` modules (`12` pinned + `iot/f03_owned_recovery_inspection.py`) contain `0` `FORBIDDEN_SYMBOLS` regex hits and `0` `subprocess`/`os.system`/`os.execv`/`os.spawnv`/`os.memfd_create` AST calls.
  - Only `iot/f03_owned_recovery.py` matches `subprocess` (line `57`: `import subprocess`, line `3467`: `subprocess.run(['openssl', 'pkeyutl', '-verify', '-pubin', '-rawin', '-inkey', f'/proc/self/fd/{fds[0]}', '-in', f'/proc/self/fd/{fds[1]}', '-sigfile', f'/proc/self/fd/{fds[2]}'], pass_fds=tuple(fds), capture_output=True, check=False, timeout=10)`) paired with `os.memfd_create('f04-review-' + name, flags=os.MFD_CLOEXEC)` (line `3462`), bounded strictly to offline Ed25519 signature verification inside `verify_supervised_recovery_authorization`, with `0` network symbols (`socket`, `http`, `urllib`, `paho`, etc.), `0` hardware/fieldbus symbols, `shell=False`, and `timeout=10`.

### 2.4 `tests/test_persistence.py` (`NON_F04_B07_MATRIX_AND_PERSISTENCE`) — Retention Clock Proof + Bounded Fixture Retest
- **Initial JUnit (Preserved):** `junit-d60r2-b07-persistence.xml` (`test_light_history_survives_store_restart_and_deduplicates`: `AssertionError: assert 2 == 0`)
- **Root Cause Proof:** `services/persistence.py` (`sha256: 379dfaaffa469b217796ab72e7cefef64b5ceced7e0d1d5e8ecaddccf56d68be`, unmodified) enforces a `30`-day retention policy in `add_light_samples()` (line `979`: `retention_cutoff = (now_dt - timedelta(days=30)).isoformat(timespec="microseconds")`, executing `DELETE FROM light_samples WHERE timestamp_utc < ?` prior to `INSERT OR IGNORE`). On `2026-12-16`, the hardcoded test fixture `now = datetime(2026, 11, 15, 8, 0, tzinfo=timezone.utc)` is `31` days old (`< 2026-11-16`), causing the second `add_light_samples()` call to prune and re-insert the `2` samples instead of deduplicating (`0`).
- **Bounded Fixture Fix & Additive Retest:** Updated only line `10` of `tests/test_persistence.py` (`sha256: ace8826c64751cee4a87fa2e89b3652054e4533ad3834cb92692d9d3bf4f6a5e`) to `now = datetime.now(timezone.utc).replace(hour=8, minute=0, second=0, microsecond=0)` without altering `services/persistence.py` retention policy. Retest passed **`6 / 6` in `0.22s`** (`junit-d60r3-test-persistence-retest.xml`, sha256 `0d5ee10c0c41df23d51e7e9c1e248261ad76db99e1c49eb3aaa39308f73a115f`).

### 2.5 `NON_F04_DB_ISOLATION` (`4/8` initial -> `8/8` under `-p pytest_db_isolation`)
- **Initial JUnit (Preserved):** `junit-d60r2-f02-db-isolation.xml` (`4/8` passed; `4` failed with `AGRISENSE_DB_PATH is required before application import` / `DID NOT RAISE DatabaseIsolationError` because `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` omitted `-p pytest_db_isolation`).
- **Additive Plugin Retest:** Executed `tests/test_f02_b3_2_database_isolation.py` with `-p pytest_db_isolation` and private `0700` `AGRISENSE_ISOLATION_ROOT` / `AGRISENSE_ISOLATION_ASSIGNED_DB` / `AGRISENSE_ISOLATION_REPORT`: **`8 / 8` passed in `0.34s`** (`junit-d60r3-f02-db-isolation-plugin.xml`, sha256 `44b3ebe565af4cf09182a98210e6775e521a229488b4eceb2c43b69aeea79a32`).

### 2.6 `NON_F04_B4_INGEST` (`40/41` passed, `1` failed) & Protected Database Inventory (§9)
- **JUnit:** `junit-d60r2-f02-b4-ingest.xml`
- **Failure (`1`):** `tests.test_f02_b4_ingest::test_repository_database_is_never_created_by_ingress` reported untracked `data/agrisense_state.sqlite3` (`sha256: 2125d894dbb5c00ea838cc8019763660d72e43826409509a1ec98938bb98463d`, `253,952` bytes, `0` rows across all `21` schema tables, created during pre-campaign collection before `AGRISENSE_DB_PATH` isolation). Per §6, it was preserved untouched (neither deleted nor committed) and verified invariant before and after all batches alongside:
  - `data/AGRIDATA.xlsx`: `d3c24840f4383886da73700fc1a07828a3f176369dfad6b68c59a318fc5019ff`
  - `tests/fixtures/vent_legacy_v1_awaiting.sqlite3`: `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c`
  - `tests/fixtures/vent_legacy_v1_moving.sqlite3`: `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8`

### 2.7 Skips (`2`)
1. `NON_F04_F03_CP03_ENTRY` (`junit-d60r2-f03-cp03-entry.xml`, `67/68`): `test_A06_accepted_f02c_source_is_unchanged` skipped (`accepted commit not reachable in this checkout`).
2. `TESTS_DISEASE_01` (`junit-d60r3-tests-disease-01.xml`, `121/122`): `test_missing_ultralytics_never_silent_classifier_fallback` skipped (`Ultralytics installed; test the full cucumber model separately`).

### 2.8 Direct Execution of `9` Script-Style `tests/test_*.py` Files
All `9` `if __name__ == "__main__":` script suites that yield `0` pytest nodes passed (`rc=0`) directly under `/home/user/p1-runtime-d60r2/venv/bin/python -B`:
`test_common.py`, `test_flow_integration.py`, `test_invalid_irrigation_readings.py`, `test_irrigation_conflicts.py`, `test_max_runtime.py`, `test_moisture_response.py`, `test_moisture_timestamp_cases.py`, `test_pre_dose_moisture.py`, `test_tank_safety.py`.

## 3. Real Model Qualification Summary Under Native GL (§11)

- **Batch:** `NON_F04_REAL_MODELS_GL` (`junit-d60r2-m3-real-models.xml`, sha256 `538c423d48e68ff3c808d00f442dc896f9700f5a71d9af7db3e99db90f517b63`)
- **Suites:** `tests/test_cucumber_real_models_integration.py`, `tests_disease/test_real_models_offline.py`, `tests_disease/test_cucumber_pipeline.py`
- **Result:** **`34 / 34 PASSED`** (`0` failures, `0` errors, `0` skips)
- **Native GL Verification:** Executed against `/home/user/p1-runtime-d60r2/deps/lib64` (`libGL.so.1`, `libEGL.so.1`, `libGLdispatch.so.0`, `libGLX.so.0`) with offline local model weights and `0` fallback/bypass.
