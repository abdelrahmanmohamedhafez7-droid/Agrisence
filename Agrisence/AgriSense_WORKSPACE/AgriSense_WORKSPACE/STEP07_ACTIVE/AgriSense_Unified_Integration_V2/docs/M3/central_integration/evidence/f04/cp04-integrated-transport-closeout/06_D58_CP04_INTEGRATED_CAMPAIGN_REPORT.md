# D58-C CP04 Integrated Transport Campaign & Regression Report

**Runtime & Broker Baseline:** D57 qualified cold runtime (`/home/user/p1-runtime-d57`, CPython `3.12.12`, SQLite `3.50.4`, OpenSSL `3.0.20`, zlib `1.3.1`) + rebuilt Mosquitto `2.0.23` (`445c7a55...`) + `f04_identity_forward.so` (`71ea58d1...`) + Paho MQTT `2.1.0` (`client.py` `5a3f0f73...`), with `P1_EXECUTABLE_ENTRY=f2b79f4580686f2c9b71614b335bb06bd35d9e1f` and `C13` fingerprint `f6b3cdf783e4d764e65c68bdb23c9d4f4c755d88cfd5f47492a5a1706c152ee6`.

**Production Code Mutations:** None (`0` production files modified; `tests/test_f04_d58_cp04_integrated_campaign.py` is additive test coverage only).

---

## 1. D58-C Integrated Connected Simulation Campaign (`3/3` PASSED)

Suite: `tests/test_f04_d58_cp04_integrated_campaign.py`
JUnit receipt: `junit-d58-cp04-integrated-campaign.xml` — **`3 passed, 0 failed, 0 errors, 0 skips`** (`186.82s`).

Every campaign executes strictly over the real connected stack: real Mosquitto `2.0.23` (`listener 127.0.0.1`, TLS >= 1.2 mTLS, `use_identity_as_username`, scoped ACLs), `f04_identity_forward.so` (`f04/trusted/`), `MqttTransport` (MQTT v5), `BrokerVerifier`, `Gateway(..., enforce_preflight=True, backend_root=BACKEND_ROOT, domain_domains=...)`, `ContinuousRuntime`, `SimulationExecutor`, and `admit_owned` F03 ledger.

1. **`test_D58_cp04_continuous_telemetry_heartbeat_and_faults`** — **PASSED** (`53.98s` approx.):
   - Enrolls main 15-channel node (`n`, `device-one`, `cred-1`) and separate camera identity (`n2`, `device-two`, `cred-cam`) with `Gateway.preflight` **enforced**.
   - Streams multi-cycle 15-channel telemetry and dual-node heartbeats (`iot_event == 9`, `iot_observation == 104` across `n` and `n2`).
   - Proves QoS-1 duplicate replay idempotency (`ingress_duplicate >= 1`, zero duplicate durable rows).
   - Proves honest degraded/missing sensor preservation (`soil_ph` absent -> `6` `soil_ph` rows across `7` main telemetry deliveries, `temperature` `quality='stale'` preserved with `1` stale row).
   - Proves wrong-identity/spoofed-topic refusal (`device-two` publishing on `agrisense/up/n` refused with zero durable mutation).
   - Proves session reconnect (`s1 -> s2`) vs boot replacement (`b1 -> b2`, `s3`) without downgrade (`iot_boot` / `iot_session` preserved cleanly).

2. **`test_D58_cp04_integrated_pump_and_dual_window_concurrent`** — **PASSED**:
   - Drives concurrent `pump_run`, `window_state` (`a` open), and `window_state` (`b` open) over one shared `GreenhouseStore`, `PumpSimulation`, `VentSimulation`, `DurablePumpReceiver`, `SimulationProtectionLoop`, and `DeviceMqttReceiver`.
   - Proves `DeviceMqttReceiver` executes `pump_run` (`simulated_running`, `reserved_today_ml > 0`, `delivered_today_ml == 0`) while cleanly refusing non-pump (`window`) downlinks on the shared node down-topic (`non_pump_skipped == 2`).
   - Proves independent Window A confirmation (`reported_state == 'open'`, `initialization_evidence.synthetic is True`) while a crossed-identity fault on Window B (`window='a'` inside `window='b'` envelope) is refused (`receipts_refused >= 1`), leaving Window A confirmed and Window B safely `closed` until Window B receives its clean ACK+result and confirms independently.
   - Proves authorized `pump_stop` over the real broker (`wire == 'transmitted'`, `DurablePumpReceiver` transitions `running -> stopped`, `rt_d` reconciles `awaiting_confirmation`, `pump.transition(..., 'confirm')` -> `confirmed`, `delivered_today_ml > 0`, `reserved_today_ml == 0`, `uncertain_today_ml == 0`).
   - Proves post-dose flow-fault accounting (`failed` with `uncertain_ml > 0`, `uncertain_today_ml > 0`, `delivered_today_ml` unchanged) and tightened daily/cycle low-water budget refusal (refused with water/budget/limit reason and `reserved_today_ml == 0`).

3. **`test_D58_cp04_nonempty_store_stop_reopen_and_conservation`** — **PASSED**:
   - Stops runtime, gateway, `SimulationExecutor`, F03 ledger, and `GreenhouseStore` cleanly while **nonempty** (`1` telemetry, `1` heartbeat, `1` confirmed Window A command).
   - Reopens all stores in fresh owner instances (`SimulationExecutor`, `admit_owned`, `GreenhouseStore`, `MainNodeSimulator` with `sequence=2` / `down_sequence=1`), verifies exact durable conservation (`iot_event == 2`, `iot_observation == 15`, `f03_command_ledger == 1`, `f03_command_outbox == 1`, `f03_operation_inbox == 1`, `reported_state == 'open'`).
   - Replays already-settled Window A `result` receipt post-reopen and verifies idempotent/stale refusal with zero state change, then verifies post-reopen Window B (`sequence=2`, `down_sequence=1`) and telemetry (`sequence=2`) advance and persist cleanly (`iot_event == 3`, `iot_observation == 30`, Window B `reported_state == 'open'`).

---

## 2. Existing CP04 Security, Reconnect, TTL, Supervised Sender & Lifecycle Suites (`165/165` PASSED)

All 17 existing CP04 security, transport, reconnect, TTL, supervised-sender, accounting, pump/window lifecycle, and recovery suites passed (`165/165`, `0` failures, `0` errors, `0` skips) on the exact D57 runtime + broker:

- **`junit-d58-cp04-security-transport.xml`** (`140 passed, 0 failed, 0 errors, 0 skips` in `430.65s`):
  - `test_f04_mqtt_tls_acl.py`
  - `test_f04_mqtt_principal.py`
  - `test_f04_trusted_publisher.py`
  - `test_f04_mqtt_reconnect.py`
  - `test_f04_d54_real_session_loss.py`
  - `test_f04_d54_owner_accounting_measurement.py`
  - `test_f04_pump_connected.py`
  - `test_f04_pump_correlated_lifecycle.py`
  - `test_f04_window_connected.py`
  - `test_f04_a5_a6_discharge.py`
  - `test_f04_d40_a06_binding.py`
  - `test_f04_continuous_runtime.py`
  - `test_f04_broker_to_f02_chain.py`
  - `test_f04_connected_lifecycle.py`
  - `test_f04_restart_recovery.py`
- **`junit-d58-cp04-ttl-supervised.xml`** (`25 passed, 0 failed, 0 errors, 0 skips` in `116.23s`, with `/home/user/p1-broker-d57/mosquitto-2.0.23/src` on `PATH`):
  - `test_f04_ttl01.py` (`5/5`)
  - `test_f04_d53_supervised_sender_qualification.py` (`20/20`)

---

## 3. Mandatory Regression Verification (`6,615` Tests, `0` Regressions)

Receipt: `junit-d58-regression-f02-f03-m3.xml` (`372.51s`, `6,615` collected: `6,600 passed, 14 inherited/environment failures, 1 skipped`):

| Domain Group | Collected | Passed | Failures / Skips | Disposition |
|---|---:|---:|---:|---|
| **F03** (`test_f03_cp03_entry.py`, `test_f03_cp03_connected.py`) | `168` | `167` | `0` failed, `1` skipped | **CLEAN (0 failures)** |
| **F02** (`test_f02_*.py`) | `5,437` | `5,426` | `11` inherited/launcher | `4` `test_f02_b3_2_database_isolation.py` require standalone `AGRISENSE_DB_PATH` launcher; `6` `test_f02_b3_2_s3_r25_global_inventory.py` reflect pre-existing F04 CP01–CP03 `services/pump_simulation.py` digest drift; `1` `test_f02_b4_ingest.py::test_repository_database_is_never_created_by_ingress` caused by `test_m3_b_real_models` `TestClient(app)` creating `data/agrisense_state.sqlite3` — re-verified **`41/41 passed`** (`9.35s`) after clearing that file |
| **M3** (`test_m3_*.py`) | `1,010` | `1,007` | `3` headless env | `3` cucumber disease inference cases (`test_m3_b_multipart_rule5.py`, `test_m3_b_real_models.py`) fail on missing `libGL.so.1` for `ultralytics`/`cv2` in the headless sandbox |

**Conclusion:** Zero regressions introduced by D58-A, D58-B, or D58-C.
