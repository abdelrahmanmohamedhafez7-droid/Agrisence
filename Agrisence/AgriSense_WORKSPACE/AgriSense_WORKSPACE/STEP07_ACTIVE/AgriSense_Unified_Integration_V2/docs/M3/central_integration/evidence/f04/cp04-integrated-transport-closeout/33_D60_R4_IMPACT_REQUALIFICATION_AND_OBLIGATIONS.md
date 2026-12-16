# D60-R4 CP04 — Impact-Based Requalification & §8 Residual Nonpass Proof Obligations

- **Decision Authority:** `F05_D60_R4A_CONTINUOUS_RECOVERY_01` / **DIRECTIVE 60-R4** (`§§7-8, 11 CP04`)
- **Precondition Parent:** `CP03` (`e14e85a8c8405470d958e12eec20805b64dd8505`)
- **Runtime:** `/home/user/p1-runtime-d60r4a` + `/home/user/p1-broker-d60r4a` (`C13=1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0`)

## 1. §7 Impact-Based Requalification Summary

All modules consuming `iot/f03_contracts.py` (`instant_sort_key`, `compare_instants`, `require_utc_instant`) and `services/pump_simulation.py` (`admit_reserved_stop_publication`, `consume_reserved_stop_publication`), plus all heavy F04 connected/reconciliation suites, F03 suites, M3-D/M3-E suites, and impacted F02 suites, were re-executed under `PYTHONDONTWRITEBYTECODE=1` and `-B`:

| Batch | JUnit Receipt | Tests | Passed | Failed | Skipped | Notes |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `CP04-IMP-01A` (`d60_pump_clock_consistency`, `stop_*`, `owner_*`, `d37_recovery_index`, `recovery_cursor`, `pump_*`, `d54_*`, `d59_*`, `transport_outcome_07`) | `junit-d60r4-impact-clock-stop-owner.xml` | 159 | 159 | 0 | 0 | 279.09s, `STRAY_MOSQUITTO=0` |
| `CP04-IMP-01B` (`gateway`, `operation_evidence`, `authority`, `window`, `d37`, `d38_boundary/conflict/proposals`, `d43`, `d44`, `f03_*`, `m3_d_*`, `m3_e_*` + `reuse_predicates` + `p1_weather`) | `junit-d60r4-impact-gateway-f03-m3.xml` | 646 | 638 | 8 | 0 | 587/587 functional F04/F03/M3 passed; `2` expected `test_f04_reuse_predicates.py` A5 blob pins on `iot/f03_contracts.py` (`7276cc8e` -> `2bec8ce4`); `6` `test_p1_regression_weather_rule4_simulation.py` cleared standalone below |
| `CP04-IMP-P1-R4` (`test_p1_regression_weather_rule4_simulation.py` standalone) | `junit-d60r4-impact-p1-weather-rule4.xml` | 51 | 51 | 0 | 0 | Cleared import-time `NOW` staleness after 14m multi-file collection |
| `CP04-IMP-A5` (`test_f04_reuse_predicates.py` standalone) | `junit-d60r4-impact-a5-reuse-predicates.xml` | 10 | 8 | 2 | 0 | Tripwire fired strictly on Central-authorized `iot/f03_contracts.py` (`7276cc8e...` -> `2bec8ce4...`); all other A5 anchors & D55 pins exact |
| `CP04-IMP-02A` (`normal_receiver_reconcile`, `d52_durable_coupled_recovery`, `connected_lifecycle`) | `junit-d60r4-impact-heavy-reconcile-d52-lifecycle.xml` | 81 | 81 | 0 | 0 | 114.01s, `STRAY_MOSQUITTO=0` |
| `CP04-IMP-02B` (`d50_actual_review`, `d53_supervised_sender_qualification`, `d58_cp04_integrated_campaign`, `d36_stop_exact_provenance`) | `junit-d60r4-impact-heavy-d50-d53-d58-d36.xml` | 36 | 36 | 0 | 0 | 305.36s, `STRAY_MOSQUITTO=0` |
| `CP04-IMP-03` (`test_f04_domain_reconciliation.py`) | `junit-d60r4-impact-domain-reconciliation.xml` | 44 | 44 | 0 | 0 | 1078.22s, `STRAY_MOSQUITTO=0` |
| `CP04-IMP-04` (29 impacted `F02` suites `b1_3`, `b2_2`, `c01`, `r1`..`r22`) | `junit-d60r4-impact-f02-suites.xml` | 2936 | 2936 | 0 | 0 | 76.35s |

## 2. §8 Remaining Applicable Nonpass Proof Obligations

1. **R25 (`tests/test_f02_b3_2_s3_r25_global_inventory.py`):**
   - Receipt: `junit-d60r4-r25-global-inventory.xml` (`13 passed, 6 failed, 0 errors, 0 skipped` in `20.93s`).
   - Preserved as `OPEN_BOUNDED_REQUIREMENT` (expected R25 G01/G02 downstream digest & callsite-inventory drift).
2. **D38 (`tests/test_f04_d38_qos_repeated.py`):**
   - Receipt: `junit-d60r4-d38-qos-repeated.xml` (`11 passed, 4 failed, 0 errors, 0 skipped` in `177.62s`, `STRAY_MOSQUITTO=0`).
   - All `4` failures are the intentional negative defect-reproduction probes (`test_qos_control_fault_before_publish_return_reproduces_wire_dup_false[0..3]`: `Failed: DID NOT RAISE AssertionError`), confirming QoS `DUP` fix holds.
3. **D36 (`tests/test_f04_d36_canonical_environment.py`):**
   - Receipt: `junit-d60r4-d36-canonical-env.xml` (`0 passed, 1 failed` in `0.17s`).
   - Fails strictly on runtime prefix `/home/user/p1-runtime-d60r4a/python312/bin/python3.12` vs historical literal `/home/user/p1-runtime-f2b79f45/python312/bin/python3.12` (`OPEN_D60R4A_PATH_DELTA`).
4. **B07-R14 (`tests/test_f03_b07_matrix.py` + live AST/regex scan):**
   - Receipt: `junit-d60r4-f03-b07-matrix.xml` (`16 passed, 1 failed` in `0.45s`).
   - `test_B07_R14_no_actuation_or_network_symbol_exists` fails solely on `14` vs `12` `iot/f03_*.py` inventory (`f03_owned_recovery.py`, `f03_owned_recovery_inspection.py`).
   - Live AST/regex scan across all `14` `iot/f03_*.py` modules confirmed: `13/14` have `0` process/memfd/network calls (`f03_connected.py:1044`, `f03_outbox.py:125`, `f03_schema.py:404` match regex `serial` only in docstrings/comments `"serialized"`, `"serialise"`, `"serialize"`), and ONLY `iot/f03_owned_recovery.py` calls `os.memfd_create` (`line 3462`) and `subprocess.run(['openssl', 'pkeyutl', '-verify', ...], pass_fds=..., shell=False, timeout=10)` (`line 3467`) inside `verify_supervised_recovery_authorization` (`0` network/hardware symbols).
5. **30-Day Retention Boundary (`tests/test_persistence.py` + live boundary probe):**
   - Receipt: `junit-d60r4-test-persistence.xml` (`6 passed, 0 failed` in `0.22s`).
   - Live boundary probe on `services/persistence.py::GreenhouseStore.add_light_samples` (`sha256` unchanged): a `29`-day-old sample deduplicates cleanly (`r29 == 0`), while a `31`-day-old sample is pruned prior to `INSERT OR IGNORE` (`r31 == 1`).
6. **DB Isolation (`tests/test_f02_b3_2_database_isolation.py`):**
   - Receipt: `junit-d60r4-f02-db-isolation-plugin.xml` (`8 passed, 0 failed` in `0.34s`) executed under `-p pytest_db_isolation` with private `0700` `AGRISENSE_ISOLATION_ROOT` and `0600` pre-created `AGRISENSE_ISOLATION_ASSIGNED_DB`.
7. **B4 Ingest in Clean Isolated Checkout Without Untracked Repository DB (`tests/test_f02_b4_ingest.py`):**
   - Receipt: `junit-d60r4-f02-b4-ingest.xml` (`41 passed, 0 failed` in `9.78s`).
   - Verified `data/agrisense_state.sqlite3` does NOT exist in `/tmp/d60r4a-exec-wt`; `test_repository_database_is_never_created_by_ingress` passed cleanly (`41/41`).
8. **F02-C `fee52a1a` Verification (`tests/test_f03_cp03_entry.py`):**
   - Receipt: `junit-d60r4-f03-cp03-entry.xml` (`68 passed, 0 failed, 0 skipped` in `54.35s`).
   - With `fee52a1a05e843d0cc0a2ca8c5ab42dcc5941d13` reachable in the isolated clone, `test_A06_accepted_f02c_source_is_unchanged` executed and **PASSED** (`iot/f02c_read.py` byte-identical to `fee52a1a`).
9. **Missing-Ultralytics Fail-Closed Refusal (`tests_disease/test_integration_contracts.py`):**
   - Receipt: `junit-d60r4-missing-ultralytics-refusal.xml` (`1 passed, 0 failed, 0 skipped` in `2.51s`).
   - Executed `test_missing_ultralytics_never_silent_classifier_fallback` inside an isolated temporary venv omitting `ultralytics*` symlinks: `ModelUnavailable('...ultralytics...')` raised fail-closed with zero silent fallback.
