# D60-C F05 Integrated Simulation Campaign & F01–F04 Traceability Matrix

**Decision / Milestone:** `D60-C` (`F05_INTEGRATED_CAMPAIGN_AND_TRACEABILITY`)
**Branch:** `arena/803721a2-agrisence`
**Parent Executable Commit (D60-B):** `6157f695d94343f9f4040618c6adb3709bf19461` (`iot/f04_domain_reconciliation.py` blob `143f549975bcb3bd66273cddcd4667ae0d2cc33e`)
**Scope Classification:** `BOUNDED_SOFTWARE_SIMULATION` (real Mosquitto `2.0.23` + `f04_identity_forward.so` + mTLS + Paho MQTT + `Gateway(enforce_preflight=True)` + `SimulationExecutor` + `PumpSimulation` + `VentSimulation` + `VentController` + `MainNodeSimulator` + `CameraNodeSimulator`; no physical GPIO, no physical MCU hardware claim, no central merge/promotion).

---

## 1. Executed F05 Integrated Campaign Receipt

- **Test File:** `tests/test_f05_d60_integrated_campaign.py` (`sha256: 9be0640c8583c97873017001516e3a43e00f93b20674dc227aaaca42fdeb016e`)
- **JUnit Receipt:** `docs/M3/central_integration/evidence/f04/cp04-integrated-transport-closeout/junit-d60-f05-integrated-campaign.xml` (`sha256: f1cb972fdf7cbefd09ec2f4dfddb54d24752632916f736a57c137e0331a0374d`)
- **Command:** `PYTHONDONTWRITEBYTECODE=1 /home/user/p1-runtime-d57/venv/bin/python -B -m pytest tests/test_f05_d60_integrated_campaign.py --junitxml=.../junit-d60-f05-integrated-campaign.xml -v`
- **Outcome:** **`3 passed, 0 failed, 0 errors, 0 skipped`** in `71.07s` (`22.632s` + `17.554s` + `30.366s`).
- **Post-Run Process Hygiene:** `ps -eo pid,comm,args | awk '$2=="mosquitto"'` returned empty (`0` surviving Mosquitto broker processes).

---

## 2. 12-Point F05 Integrated Campaign Coverage Matrix

| # | Campaign Requirement | Test Function | Exact Executed Path & Verified Assertion |
|---|---|---|---|
| 1 | Preflight & ownership enforcement | `test_F05_01` | `Gateway(..., backend_root=nonexistent, enforce_preflight=True)` refuses startup (`GatewayRefused`); live `SimulationExecutor` + `admitted_ledger` enforce exclusive F02/F03 ownership. |
| 2 | Concurrent autonomous MainNode + CameraNode wire ingestion | `test_F05_01` | `MainNodeSimulator` (`n1`, `d1`) and `CameraNodeSimulator` (`n2`, `d2`) emit concurrent telemetry + heartbeats over real Mosquitto mTLS -> `RuntimeCounters.ingress_newly_admitted >= 6`. |
| 3 | Daytime dual-window isolation & daytime closure (`C4-2`, Correction A) | `test_F05_02` | Fixed daytime scenario clock (`2026-12-11T12:00:00Z`): Window A opens (`30.5 °C`) while Window B stays `closed`; after `650s` dwell and temp drop to `21.5 °C`, Window A closes (`reported_state == 'closed'`). Nighttime policy remains open (`C4-2`). |
| 4 | Hazard interlocks (weather/rain + low tank) | `test_F05_02`, `test_F05_03` | Correction A: adverse `rain_weather` (`rain_mm=5.2, wind_speed_m_s=11.5`) blocks Window B via `evaluate_vent_decision` (`status=='blocked'`, `safe_to_move is False`) and `VentSimulation.create_operation` raises `VentSimulationError`. Low-water tank (`level_pct=3.0%`) refuses pump preparation (`PreparationRefused`, `blocked_tank`). |
| 5 | Wire & receipt replay idempotency | `test_F05_01`, `test_F05_03` | Republishing QoS-1 telemetry frame yields `ingress_newly_admitted == 0` and `ingress_duplicate >= 1`; replaying settled `res3_frame` after store reopen yields `receipts_newly_durable == 0` and unchanged `f03_operation_inbox` row count. |
| 6 | Pump clock & measurement consistency (`D60-B` integrated) | `test_F05_03` | On divergent past daytime clock (`2026-12-11T12:00:00Z`), `op1` completes full F03/F04 broker dispatch, `ack` + `result` -> `simulated_running`, `stop`, and `confirm` with `delivered_ml=140.0, flow_ml_per_min=105.0, execution_duration_s=80.0` (`status == 'confirmed'`); after `305s` cooldown (`wait_s=300`), `op2` genuinely expired (`clock.advance(310)`) fails closed (`status == 'failed'`). |
| 7 | Conflict, impostor & malformed frame containment (Correction B) | `test_F05_01` | `d2` impersonating `n1` on `agrisense/up/n2` and malformed payload `b'{not-valid-json'` on `agrisense/up/n1` increment `ingress_refused >= 2` (exact gateway counter per Correction B; no uncaptured MQTT v5 numeric PUBACK code claimed); healthy `n1` telemetry immediately succeeds (`ingress_newly_admitted >= 1`). |
| 8 | Boot & session rotation | `test_F05_03` | `executor.start_boot(..., 'b2', 's2', new_boot=True)` + `record_f03_authority(..., boot_id='b2', session_id='s2', authority_revision=2)` rotates authority cleanly; `cmd2` (`s1`) fails closed while `cmd3` (`s2`) dispatches and admits `ack` + `result`. |
| 9 | Non-empty SQLite restart recovery | `test_F05_03` | Closed all SQLite owners (`ledger`, `SimulationExecutor`) after `op1` (`confirmed`), `op2` (`failed`), and `op3` (`simulated_running`), reopened `ledger2`, `store2`, `pump2`, `ex2`, and verified exact row-count conservation (`f03_command_ledger`, `f03_operation_inbox`, `f03_command_outbox`), empty outbox (`claim_next is None` — no re-dispatch on restart), and preserved `simulated_running` state. |
| 10 | Rollback & water accounting conservation | `test_F05_03` | `pump2.accounting_for_resource(..., now=clock())` confirms `delivered_today_ml == 140.0` (`op2` failed + `op3` unconfirmed contribute `0.0 mL` delivered debit). |
| 11 | Mosquitto topic/ACL & resource lane isolation | `test_F05_01`, `test_F05_02` | `d2` cannot inject `n1` frames over `agrisense/up/n2` (`ingress_refused`); Window A and Window B maintain independent command/state lanes. |
| 12 | Affirmative resource & process cleanup (Correction C) | `test_F05_01`, `test_F05_02`, `test_F05_03` | Every test runs `_assert_affirmative_cleanup(...)` verifying `harness._proc.poll() is not None`, `/proc/<pid>` absent, broker TCP port closed, client/emitter threads dead, and SQLite ledger connections closed (`SELECT 1` fails after `close()`). |

---

## 3. Complete F01–F04 Traceability Matrix (with Central Corrections A–E)

| Layer / Checkpoint | Core Modules / Contracts | Authoritative Tests & Evidence Packets | Current Disposition & Notes |
|---|---|---|---|
| **F01** (Wire Contract v3 & Identity) | `iot/f01_contracts.py` (`f01-msg/3.0`, RFC8785 JCS/SHA-256, `<=65536` UTF-8 JSON) | `docs/M3/M3_F_F01_E2_R1_FINAL_CONTRACT_EVIDENCE.md`, `tests/test_f01_*.py` | `ACCEPTED` (no wire contract modifications in D57–D60). |
| **F02-B1..B3.2** (Durable DB, Registry, Sessions, Compatibility) | `iot/f02_b1_preflight.py`, `iot/f02_managed_database.py`, `iot/f02_registry.py`, `iot/f02_sessions.py`, `iot/f02_b23_executor.py`, `preprocessing/feature_compatibility.py` | `docs/M3/M3_F_F02_B1_*`, `B2_*`, `B3_1_*`, `B3_2_*`, `docs/M3/central_integration/evidence/s5/`, `junit-d59-f02-database-isolation.xml` (`8/8` isolated) | `ACCEPTED_BOUNDED`; `SimulationExecutor` single-owner thread + flock preflight enforced in F05 campaign. |
| **F02-B4** (Atomic Telemetry/Heartbeat Ingress) | `iot/f02_ingest.py` (`IngressSession`, replay key, JCS/SHA, cursor/gap) | `docs/M3/central_integration/evidence/f02-b4/`, `junit-d59-f02-b4-ingest.xml` (`41/41`) | `ACCEPTED_BOUNDED`; exercised live via `Gateway.admit_ingress` in `test_F05_01`. |
| **F02-C** (Freshness & Liveness Worker) | `iot/f02_c_*.py`, `iot/f02_freshness.py` | `docs/M3/central_integration/evidence/f02-c/`, `junit-d59-f03-f02c-identity.xml` (`1/1`) | `ACCEPTED_BOUNDED`. |
| **F03** (Command Ledger, Outbox, Inbox, Domain Prep) | `iot/f03_ledger.py`, `iot/f03_outbox.py`, `iot/f03_connected.py`, `iot/f03_prepare.py`, `iot/f03_domain.py`, `services/pump_simulation.py`, `services/vent_simulation.py`, `services/vent_controller.py` | `docs/M3/central_integration/evidence/f03/`, `tests/test_f03_*.py`, `tests/test_m3_d_pump_simulation.py`, `tests/test_m3_e_vent_controller.py` | `ACCEPTED_BOUNDED`; weather/interlock evidence preserved in `test_m3_e_*` and `test_f04_dual_window.py` (Correction A). |
| **F04-CP01..CP03** (Gateway, Mosquitto Principal Forward Plugin, Continuous Runtime) | `iot/f04_gateway.py`, `iot/f04_principal.py`, `iot/f04_broker_verifier.py`, `iot/f04_runtime.py`, `iot/f04_mqtt_adapter.py`, `f04_identity_forward.so` | `docs/M3/central_integration/evidence/f04/cp01-*`, `cp02-*`, `cp03-*`, `tests/test_f04_d44_supervised_gateway.py` (Correction E) | `ACCEPTED` (`CP01`, `CP02`, `CP03`); cold runtime `C13_FINGERPRINT=f6b3cdf7...` verified (`junit-d60-a06-entry.xml`, `10/10`). |
| **F04-CP04** (Integrated Transport Closeout & D59 Gap Closure) | Same + `iot/f04_camera_node.py`, `iot/f04_main_node.py` | `06_D58_CP04_INTEGRATED_CAMPAIGN_REPORT.md` (`03052baf...`), `10_D59_CP04_SOURCE_EVIDENCE_CLOSURE.md` (`42db1b7f...`), `11_D59_FINAL_F04_QUALIFICATION_CANDIDATE.json`, `12_D60_F04_GENERAL_CENTRAL_BOUNDED_ACCEPTANCE.md` | `ACCEPTED_BOUNDED` (`F04_ACCEPTED=TRUE`, `C4-1`..`C4-3` per Correction D, D51/D52/D44 preserved per Correction E). |
| **D60-B** (`PUMP_CLOCK_CONSISTENCY`) | `iot/f04_domain_reconciliation.py` (`143f5499...`) | `13_D60_PUMP_CLOCK_CONSISTENCY_CLOSURE.md`, `junit-d60-pump-clock-repro-old-blob.xml` (`4t/3f`), `junit-d60-pump-clock-fixed.xml` (`4/4`), `junit-d60-b-affected-pump-reconciliation.xml` (`331/331`) | `CLOSED_VERIFIED_BOUNDED_SOFTWARE_SIMULATION`. |
| **D60-C** (F05 Integrated Campaign & Traceability) | `tests/test_f05_d60_integrated_campaign.py` (`9be0640c...`) | `14_D60_F05_INTEGRATED_CAMPAIGN_AND_TRACEABILITY.md`, `junit-d60-f05-integrated-campaign.xml` (`3/3`) | **`EXECUTED_VERIFIED_BOUNDED_SOFTWARE_SIMULATION`** (pending full D60-D regression & D60-E protocol supplement for Final F05 Candidate). |
