# Directive 60-R1 — Survival Audit, Latest Delta Qualification & Regression Recovery Plan

**Decision / Milestone:** `D60-R1` (`SURVIVAL_AUDIT_AND_CONTINUATION_RECOVERY`)  
**Branch:** `arena/803721a2-agrisence`  
**Authenticated Remote Head at D60-R1 Entry:** `ffb031feddd41bf7182d0d66f2a212c232e1ebf1` (`tree eb238da19262f7a6358bc4fcd8f9c2b2476f8c60`, parent `40dcf39c834f51851a2116c0b6d8f3ca870c4839`)  
**Central Base (`arena/b7904c38-agrisence`):** `3649cc69e16ecd49d80ca08a0bf806738a1f888f`  
**Main (`main`):** `d80f903eb4d980c8e21d64447c31fc904f860a86`  
**A06 Binding (`tests/f04_a06_binding.py`):** Untouched (`git hash-object`: `a0ddc6071c9699fd7a40af7a65571ca4c92dc2f8`, `sha256: 2dda10a5c18887b4ceef5d5c26d46e09ecee8ed57a02e708805025b1b73b2045`)

---

## 1. Survival Audit After Overnight Sandbox Transition

Upon resuming under `DIRECTIVE 60-R1`, the sandbox environment was audited before taking any execution or cleanup action:

1. **Repository & Remote Git Survival (`VERIFIED_EXACT`):**
   - `/home/user/Agrisence` survived cleanly at `a3d19838a21d3171170545d561fcf727a41a894f` with its original `146` historical dirty paths untouched.
   - `origin/arena/803721a2-agrisence` survived at exact `ffb031feddd41bf7182d0d66f2a212c232e1ebf1` and was fetched read-only into a fresh detached execution worktree `/tmp/d57-exec-wt`.
2. **External P1 Runtime / Broker / Evidence Survival (`ABSENT`):**
   - `/home/user/p1-runtime-d57` (`CPython 3.12.12`, `deps/lib*`, `cv2`, `torch`, `rfc8785`, `pytest`): **ABSENT** (`No such file or directory`).
   - `/home/user/p1-broker-d57` (`mosquitto 2.0.23`, `f04_identity_forward.so`, Paho `2.1.0`): **ABSENT** (`No such file or directory`).
   - `/home/user/p1-evidence-d57` (`C13.json` `f6b3cdf783e4d764e65c68bdb23c9d4f4c755d88cfd5f47492a5a1706c152ee6`): **ABSENT** (`No such file or directory`); the exported cold record remains durably committed in Git at `d57-p1-r7f-export/stages/C13.json` (`sha256: e531bf3d7d6592c9250b525f5f27c011cb47af9ac0f57e15a35dd52e7a1aeb2f`).
   - Only base Debian system `/usr/bin/python3` (`Python 3.11.2`) exists in the restarted sandbox.
   - Per `DIRECTIVE 60-R1 §2`, **no unauthorized replacement runtime was constructed**, `tests/f04_a06_binding.py` was **not modified or bypassed**, and the missing P1 prefixes are preserved as an exact blocking condition.
3. **Host Resources & Process Hygiene:**
   - Disk: `19 GiB` available on `/` (`8%` used, `5,679,000` free inodes); RAM: `3,634 MiB` available of `3,939 MiB` total.
   - Processes: `0` running `mosquitto` processes, `0` running `pytest` processes.
4. **Unpublished `/tmp/d57-exec-wt` Artifact Disposition (`NOT_RETAINED_ON_DISK`):**
   - Because `/tmp` does not persist across Arena sandbox restarts, uncommitted `junit-d60-d-*.xml` batch XMLs produced prior to the tool-call pause did not survive on disk. They are **NOT** claimed as retained JUnit files and must be re-captured into Git after P1 recovery.

---

## 2. Preserved Committed Evidence Inventory (Never Misattributed)

| Milestone | Commit | Tested Executable Subject (`f04_domain_reconciliation.py` blob) | Preserved Committed JUnit / Artifact | Attribution Boundary |
|---|---|---|---|---|
| **D60-A** | `1ac8e4f1` | Pre-fix | `junit-d60-a06-entry.xml` (`10/10 PASS`), `12_D60_F04_GENERAL_CENTRAL_BOUNDED_ACCEPTANCE.md` | Validated D57 runtime entry against `a0ddc607...`. |
| **D60-B** | `6157f695` | `143f549975bcb3bd66273cddcd4667ae0d2cc33e` | `junit-d60-pump-clock-repro-old-blob.xml` (`4t/3f`), `junit-d60-pump-clock-fixed.xml` (`4/4` on `143f5499...`), `junit-d60-b-affected-pump-reconciliation.xml` (`331/331` on `143f5499...`) | **MUST NOT** be attributed to `239c048a8...` (`ffb031fe`). |
| **D60-C** | `40dcf39c` | `143f549975bcb3bd66273cddcd4667ae0d2cc33e` | `junit-d60-f05-integrated-campaign.xml` (`3/3 PASS` in `71.07s`), `14_D60_F05_INTEGRATED_CAMPAIGN_AND_TRACEABILITY.md` | `test_F05_03` uses `pump.transition` for STOP/confirm; **`test_F05_04`** added in D60-R1 closes authenticated wire-origin measurement. |
| **D60-D (Increment)** | `ffb031fe` | `239c048a875497b7d5ad54f37881a841d22a007a` | `junit-d60-pump-clock-fixed.xml` (`4/4 PASS` in `14.24s`, `sha256: c2c91f25...`) | Only JUnit currently committed against `239c048a8...`. |
| **D60-R1 §5** | `200c4898` | `239c048a875497b7d5ad54f37881a841d22a007a` | `tests/test_f05_d60_integrated_campaign.py` (`sha256: 1fa07de0...`, syntax-verified `py_compile`) | Adds `test_F05_04_preflight_connected_pump_authenticated_measurement_and_accounting`; runtime execution pending P1 recovery. |

---

## 3. Causal Necessity & Scope Qualification of Latest Delta (`239c048a8`)

- **Diff (`40dcf39c..ffb031fe`, `iot/f04_domain_reconciliation.py`):**
  - `1` production file changed (`+11 / -2` lines): imports `json`, decodes `events[-1].get('payload')` when stored as a JSON string by `PumpSimulation.get()`, and reads `from_state = last_ev.get('from_state') or last_payload.get('from_state')` and `reason_text = last_ev.get('reason') or last_payload.get('reason') or ''` when checking lazy `runtime_exceeded` transitions from `simulated_running`.
- **Root Cause & Causal Necessity:**
  - `services/pump_simulation.py` (`PumpSimulation.get()`) returns `events` rows from `pump_simulation_events`, where `from_state` and `reason` live inside the JSON-serialized `payload` column rather than as top-level dict keys.
  - When `reconcile_pump` saw a `failed` operation whose `simulated_running` lease had lazily expired (`runtime_exceeded`), reading only top-level `last_ev.get('from_state')` evaluated to `None`, causing `reconcile_pump` to misclassify a genuine overrun as `already_terminal` instead of `measured_run_exceeded_authorization` whenever `execution_duration_s > authorized_runtime`.
  - Under `test_D06_overrun_is_decided_by_measured_duration_not_by_latency`, this manifested stochastically when real-clock scheduling pushed `simulated_running` past its deadline before `reconcile_pump` executed.
- **Exact Regression Impact Scope:**
  - **Directly importing `iot/f04_domain_reconciliation.py` or `reconcile_pump` (`18` files):** `test_f03_d50_review_boundary.py`, `test_f04_d36_stop_exact_provenance.py`, `test_f04_d37_recovery_index.py`, `test_f04_d38_frozen_f01_boundary.py`, `test_f04_d44_supervised_gateway.py`, `test_f04_d50_actual_review.py`, `test_f04_d52_durable_coupled_recovery.py`, `test_f04_d53_supervised_sender_qualification.py`, `test_f04_d54_real_session_loss.py`, `test_f04_d58_cp04_integrated_campaign.py`, `test_f04_d59_cp04_gap_closure.py`, `test_f04_d60_pump_clock_consistency.py`, `test_f04_domain_reconciliation.py`, `test_f04_normal_receiver_reconcile.py`, `test_f04_operation_evidence_connected.py`, `test_f04_owner_stop_admission.py`, `test_f04_recovery_cursor.py`, `test_f05_d60_integrated_campaign.py`.
  - **Transitively importing `test_f04_domain_reconciliation` or `_normal_run` (`6` additional files):** `test_f04_d37_connected_stress.py`, `test_f04_d38_connected_conflict.py`, `test_f04_d40_mqtt_wire.py`, `test_f04_d43_sender_debug.py`, `test_f04_d43_sender_fence.py`, `test_f04_d45_alternative_sender.py`, `test_f04_runtime_routing.py` (7 total additional including `test_f04_d38_frozen_f01_boundary` already above -> `24` unique affected test files).
  - **Unaffected:** All `213` non-F04/F05 files except `test_f03_d50_review_boundary.py` (`212` files) do not import `f04_domain_reconciliation.py`; however, because pre-reset `/tmp` JUnit receipts were not committed, the complete `301`-file final-subject regression must be executed and committed after P1 recovery.

---

## 4. Exact 301-File Final Regression & Recovery Execution Plan

Once `/home/user/p1-runtime-d57`, `/home/user/p1-broker-d57`, and `/home/user/p1-evidence-d57` (`C13_FINGERPRINT=f6b3cdf783e4d764e65c68bdb23c9d4f4c755d88cfd5f47492a5a1706c152ee6`) are restored via the authorized cold-recovery procedure (`scripts/parallel/p1-runtime/recover_runtime.py recover /home/user/p1-runtime-d57 --cold --broker /home/user/p1-broker-d57 --evidence /home/user/p1-evidence-d57 --entry f2b79f4580686f2c9b71614b335bb06bd35d9e1f`), execute in exact order with `PYTHONDONTWRITEBYTECODE=1` and `LD_LIBRARY_PATH=/home/user/p1-runtime-d57/deps/lib:/home/user/p1-runtime-d57/deps/lib64`:

1. **Verify P1 & A06 Live Entry (`10` tests):** `tests/test_f04_d40_a06_binding.py` (using untouched blob `a0ddc6071c9699fd7a40af7a65571ca4c92dc2f8`).
2. **Execute Updated F05 Integrated Campaign (`4` tests, including `test_F05_04`):** `tests/test_f05_d60_integrated_campaign.py` -> commit `junit-d60-f05-integrated-campaign.xml`.
3. **Execute Non-F04/F05 Suites (`213` files) Under Mandatory Isolation & Native GL:**
   - `scripts/f02_b3_2_runtime/isolated_pytest.py` for `test_f02_b3_2_database_isolation.py`, `test_f02_b4_ingest.py`, `test_m3_b_real_models.py`, `test_m3_b_multipart_rule5.py`, and the remaining `207` non-F04/F05 files (preserving `data/` free of `agrisense_state.sqlite3`).
   - `pytest` on `test_f03_cp03_entry.py` (with `AGRISENSE_DB_PATH` isolated to `tmp` so `data/` remains clean) and `test_f02_b3_2_s3_r25_global_inventory.py` (preserving its `6` `OPEN_BOUNDED_REQUIREMENT` G01/G02 nodes honestly without mutation or silent exclusion).
4. **Execute Full F04 Suite (`87` files) in Bounded Batches (`<= 9` files/batch to prevent `1200s` timeouts):**
   - `F04_B1` (`1..32`: `test_f04_a5_a6_discharge.py .. test_f04_d44_supervised_gateway.py`)
   - `F04_B2A` (`33..45`: `test_f04_d45_alternative_sender.py .. test_f04_d60_pump_clock_consistency.py`)
   - `F04_B2B1` (`46..52`: `test_f04_device_mqtt.py .. test_f04_gateway.py`)
   - `F04_B2B2` (`53..60`: `test_f04_lifecycle_corrections.py .. test_f04_normal_receiver_reconcile.py`)
   - `F04_B3A` (`61..69`: `test_f04_operation_evidence_connected.py .. test_f04_pump_correlated_lifecycle.py`)
   - `F04_B3B` (`70..78`: `test_f04_pump_lifecycle.py .. test_f04_stop_deployment_gate.py`)
   - `F04_B3C` (`79..87`: `test_f04_stop_final_admission.py .. test_f04_window_connected.py`)
5. **Preserve Known Pre-Existing Non-Passes Transparently (Do Not Mutate Source Tests):**
   - `6` `OPEN_BOUNDED_REQUIREMENT` nodes in `test_f02_b3_2_s3_r25_global_inventory.py` (downstream G01/G02 adoption baseline on `services/pump_simulation.py`).
   - `4` historical D38 `with pytest.raises(AssertionError)` probes in `test_f04_d38_qos_repeated.py` (behavior fixed in P1 Paho client).
   - `1` hardcoded superseded D36 runtime path (`/home/user/p1-runtime-f2b79f45`) in `test_f04_d36_canonical_environment.py`.
   - `1` pre-D52 hardcoded 12-module assertion in `test_f03_b07_matrix.py::test_B07_R14_no_actuation_or_network_symbol_exists` (`14` `iot/f03_*.py` files post-D52).
   - `1` date-relative 30-day retention fixture (`2026-11-15` vs `>= 2026-12-16`) in `test_persistence.py::test_light_history_survives_store_restart_and_deduplicates`.
   - Any unexpected applicable failure blocks final F05 qualification.
