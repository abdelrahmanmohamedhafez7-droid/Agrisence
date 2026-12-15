# F04 CP04 — Integrated Transport Closeout Entry & Coverage Inventory

`CHECKPOINT=F04_CP04_INTEGRATED_TRANSPORT_CLOSEOUT`  
`CANONICAL_EVIDENCE_DIR=docs/M3/central_integration/evidence/f04/cp04-integrated-transport-closeout/`  
`UPSTREAM_CP03_DECISION=F04_CP03_GENERAL_CENTRAL_FINAL_ACCEPTANCE_01` (`F04_CP03_ACCEPTED=TRUE`, `BOUNDED_SOFTWARE_SIMULATION`)  
`P1_COLD_RECOVERY_DECISION=F04_D57_P1_COLD_RUNTIME_RECOVERY_01` (`COLD_RUNTIME_QUALIFIED` on `/home/user/p1-runtime-d57` and `/home/user/p1-broker-d57`)  
`CONNECTED_A06_STATUS=BLOCKED_BY_RUNTIME_AUTHORIZATION` (`tests/f04_a06_binding.py` untouched; bound to absent D53 runtime)  
`F04_ACCEPTED=FALSE` (`CP04` entry & coverage inventory only; no qualified connected CP04 execution run or claimed)

---

## 1. Authoritative Original F04 CP04 Requirements Sources

All CP04 requirements were recovered from the tracked repository specifications and F04 checkpoint obligation registers:

1. **`docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` (§6.5 F04):**
   - Continuous bidirectional simulated node clients using real versioned contracts (`f01-msg/3.0`) and actual F02/F03/F04 domain paths.
   - F02 telemetry and heartbeat; F03 command issuance, outbox claim/dispatch, ACK, result, and domain correlation.
   - Main node + camera command stub + local interlocks/fault simulation.
   - Candidate MQTT Mosquitto only with proven trusted publisher principal propagation (`f04_identity_forward.so` + `BrokerVerifier`), per-device credentials, scoped ACLs, TLS >= 1.2 mTLS, no shared credentials, no retained stale commands, expected QoS 1 duplicate handling.
   - Automated transport trace, malformed/foreign/auth failures, reconnect, boot/version negotiation with no downgrade, expiry & deduplication, no actuation, continuous headless backend operation with Flutter/Swagger closed, persistent stores/restart, and same domain services as approved future gateway (no second business authority or alternate rule engine).
2. **`docs/M3/central_integration/evidence/f04/cp01-gateway-core/REMAINING_OBLIGATIONS.md` (`C4-1`..`C4-3`):**
   - `C4-1`: End-to-end acceptance with a real transport, real device identity, and the full F01/F02/F03 path.
   - `C4-2`: Resolve nighttime ventilation policy question (`VENTILATION_FINDING.md`) before any integrated command acceptance relying on nighttime window movement.
   - `C4-3`: G01–G06 remain unlaunched during F04.
3. **`docs/M3/central_integration/evidence/f04/cp01-gateway-core/TRANSPORT_INTERFACE_SPEC.md` & `cp01-r1-connected-boundary/CP02_PREPARATION_UPDATED.md`:**
   - Frozen `TransportPort` boundary; `AuthenticatedPrincipalContext` owned solely by verified broker channel (`BrokerVerifier` + `f04_identity_forward.so`); R1–R8 reconnect/QoS 1 semantics; `DispatchInterrupted` preserving `CLAIMED` non-retryability.
4. **`docs/M3/central_integration/evidence/f04/preparation/02_CENTRAL_DECISIONS_AND_REUSE_QUALIFICATIONS.md` & D56 (`129_D56_FINAL_CP03_CENTRAL_EVIDENCE_RECONCILIATION.md`):**
   - `F04_SCHEMA_POSTURE=REFUSE_INCOMPATIBLE_SCHEMA_NO_AUTOMATIC_MIGRATION`.
   - Retained cross-checkpoint residuals: `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE`, `A5_R1_Q02=NOT_CLAIMED_BY_CP03`, `OWNER_ACCOUNTING_COST_RESIDUAL=MEASURED_OPEN_FOR_INTEGRATED_SCALABILITY`, `B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED`, `P5_ACTUAL_IMPORT=PENDING`, `RT02`, `A2`, `A4`.

---

## 2. Classification Matrix (Requirements A–K & Carried CP04 Obligations)

Each requirement uses the exact five-state taxonomy:
- `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`
- `READY_FOR_CURRENT_INTEGRATED_EXECUTION`
- `BOUNDED_IMPLEMENTATION_GAP`
- `BLOCKED_BY_RUNTIME_AUTHORIZATION`
- `NOT_APPLICABLE_WITH_EXACT_REASON`

| Item | Requirement / Scope | Actual Existing Implementation (`iot/`, `services/`, `scripts/`) | Actual Test Coverage (`tests/`) | Classification | Exact Basis & Boundary |
|---|---|---|---|---|---|
| **A** | Continuous bidirectional simulation loop | `iot/f04_runtime.py` (`ContinuousRuntime`), `iot/f04_gateway.py`, `iot/f04_mqtt_adapter.py`, `iot/f04_supervised_gateway.py` | `test_f04_continuous_runtime.py` (6), `test_f04_runtime_routing.py` (8), `test_f04_lifecycle_corrections.py` (17), `test_f04_d44_supervised_gateway.py` (1), `test_f04_d53_supervised_sender_qualification.py` (14) | **Module/CP03:** `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`<br>**Connected D57 CP04 run:** `BLOCKED_BY_RUNTIME_AUTHORIZATION` | Prior CP03 bounded simulation accepted (`D55/D56/D57-Inc1`). Fresh connected execution against `tests/f04_a06_binding.py` requires Central runtime rebinding for `/home/user/p1-runtime-d57`. |
| **B** | F02 telemetry & heartbeat over real path | `iot/f02_ingest.py`, `iot/f02_sessions.py`, `iot/f02_b23_executor.py`, `iot/f04_main_node.py`, `iot/f04_gateway.py` | `test_f04_main_node.py` (9), `test_f04_broker_to_f02_chain.py` (1), `test_f04_broker_integration.py` (14), `test_f04_d52_durable_coupled_recovery.py` (4) | **Module/CP03:** `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`<br>**Connected D57 CP04 run:** `BLOCKED_BY_RUNTIME_AUTHORIZATION` | Honest channel-level units enforced (`raw_adc`, `illuminance` lux, `flow_pulses`, `float_low`/`float_high`). Connected D57 execution awaits Central A06 authorization. |
| **C** | F03 command issuance, outbox claim/dispatch, ACK, result, domain correlation | `iot/f03_ledger.py`, `iot/f03_outbox.py`, `iot/f03_inbox.py`, `iot/f03_connected.py`, `iot/f04_domain_reconciliation.py`, `iot/f04_gateway.py` | `test_f04_connected_lifecycle.py` (34), `test_f04_domain_reconciliation.py` (43), `test_f04_operation_evidence_connected.py` (12), `test_f04_durable_issuance.py` (12), `test_f04_causal_controls.py` (11) | **Module/CP03:** `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`<br>**Connected D57 CP04 & A6 reuse:** `BLOCKED_BY_RUNTIME_AUTHORIZATION` | `ACK != completion`; `DOMAIN_OUTCOME_UNKNOWN` non-retryable. `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE` remains open for claiming F04 reconciliation as accepted downstream reuse. |
| **D** | Pump + independent dual-window A/B lifecycles | `services/pump_simulation.py`, `services/vent_simulation.py`, `services/vent_controller.py`, `iot/f04_main_node.py::DurablePumpReceiver` | `test_f04_pump_connected.py` (5), `test_f04_pump_correlated_lifecycle.py` (3), `test_f04_pump_lifecycle.py` (5), `test_f04_dual_window.py` (8), `test_f04_window_connected.py` (5), `test_f04_normal_receiver_reconcile.py` (33) | **Domain/CP03:** `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`<br>**Connected D57 run:** `BLOCKED_BY_RUNTIME_AUTHORIZATION`<br>**Policy/Scalability (`C4-2`, `OWNER_ACCOUNTING_COST_RESIDUAL`):** `BOUNDED_IMPLEMENTATION_GAP` | Windows A and B isolated (`vent_v1:[farm,plot,'a'|'b']`, synthetic position with no limit switch). Retains `C4-2` nighttime ventilation policy confirmation & `OWNER_ACCOUNTING_COST_RESIDUAL=MEASURED_OPEN_FOR_INTEGRATED_SCALABILITY` before integrated acceptance. |
| **E** | Local interlocks & fault simulation | `iot/f04_device_protection.py` (`SimulationProtectionLoop`), `iot/f04_main_node.py` (`DegradedObservation`), `services/vent_fault_assessment.py`, `services/vent_hazard_matrix.py` | `test_f04_device_protection.py` (4), `test_f04_device_pump_receiver.py` (21), `test_f04_device_mqtt.py` (13) | **Software simulation:** `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`<br>**Physical MCU safety:** `NOT_APPLICABLE_WITH_EXACT_REASON` | Software supervision timeouts & fault degradation proven; physical wiring, relay ratings, and ESP32 firmware protection are deferred to Embedded team / Gate FULL (`M4-B`/`M4-C`). |
| **F** | Camera command stub & honest non-claims | `iot/f04_camera_node.py` (`CameraNodeSimulator`, `CAPTURE_ADMISSION_BLOCKER`) | `test_f04_camera_node.py` (10) | **F01 heartbeat & stub correspondence:** `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`<br>**Connected `capture_status` admission:** `BOUNDED_IMPLEMENTATION_GAP`<br>**Real HTTPS JPEG upload & R5 inference:** `NOT_APPLICABLE_WITH_EXACT_REASON` | Camera heartbeat reaches F02 (`test_G5_j`). `CAPTURE_ADMISSION_BLOCKER` records exact gap: `INBOUND_DELIVERY_KINDS` excludes `capture_status`, F02 has no capture table, `iot/f03_contracts.INTENTS` has no capture intent. Full JPEG upload/storage/R5 inference belong to `G03`. |
| **G** | Reconnect, boot replacement, version check/no downgrade, expiry, duplicates, replay, late/conflicting, fail-closed | `iot/f04_mqtt_adapter.py`, `iot/f04_runtime.py`, `iot/f03_inbox.py`, `iot/f02_sessions.py`, `iot/f01_contracts.py` | `test_f04_restart_recovery.py` (17), `test_f04_d54_real_session_loss.py` (3), `test_f04_ttl01.py` (5), `test_f04_mqtt_reconnect.py` (4), `test_f04_d38_qos_repeated.py` (4), `test_f04_d38_frozen_f01_boundary.py` (6), `test_f04_d38_connected_conflict.py` (4) | **Module/CP03:** `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`<br>**Connected D57 CP04 run:** `BLOCKED_BY_RUNTIME_AUTHORIZATION` | Session-preserving reconnect vs boot replacement, QoS 1 deduplication, TTL pre-send refusal, `DispatchInterrupted` `CLAIMED` safety, and `f01-msg/3.0` no-downgrade verified in CP03; fresh connected run awaits A06 binding. |
| **H** | Broker principal propagation, TLS >=1.2 mTLS, per-device creds, scoped ACLs, no retained stale commands | `scripts/f04_broker/f04_identity_forward.c`, `iot/f04_broker_verifier.py`, `iot/f04_tls.py`, `iot/f04_mqtt_principal.py`, `iot/f04_principal.py` | `test_f04_trusted_publisher.py` (13), `test_f04_mqtt_tls_acl.py` (13), `test_f04_broker_verifier.py` (18), `test_f04_mqtt_principal.py` (11), `test_f04_mqtt_adapter.py` (8) | **Loopback broker/CP02-R2/CP03:** `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`<br>**D57 P1 C10/C11 rebuild:** `READY_FOR_CURRENT_INTEGRATED_EXECUTION` (subject to A06)<br>**Non-loopback/production PKI:** `NOT_APPLICABLE_WITH_EXACT_REASON` | Mosquitto 2.0.23 + `f04_identity_forward.so` + Paho 2.1.0 freshly built & C11-verified on D57. Production broker endpoints and real PKI are out of scope for simulation CP04. |
| **I** | Headless backend simulator without Flutter/Swagger UI | `iot/f04_runtime.py`, `iot/f04_main_node.py`, `iot/f04_camera_node.py`, `iot/f04_device_mqtt.py` | All `test_f04_*.py` suites run purely headless without FastAPI/Swagger/Flutter | `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE` (and `READY_FOR_CURRENT_INTEGRATED_EXECUTION` for isolated non-A06 runs) | Zero dependency on UI polling or Swagger; connected integrated acceptance on D57 remains gated on A06 runtime binding. |
| **J** | Persistent stores & restart/recovery durability | `iot/f02_database.py`, `iot/f03_schema.py`, `services/persistence.py`, `iot/f04_main_node.py::DurablePumpReceiver`, `iot/f04_recovery_index.py` | `test_f04_d52_durable_coupled_recovery.py` (4), `test_f04_restart_recovery.py` (17), `test_f04_d37_connected_stress.py` (3), `test_f04_recovery_cursor.py` (9) | **SQLite simulation:** `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`<br>**Production DB migration / PostgreSQL:** `NOT_APPLICABLE_WITH_EXACT_REASON` | `F04_SCHEMA_POSTURE=REFUSE_INCOMPATIBLE_SCHEMA_NO_AUTOMATIC_MIGRATION`. Full schema migration & backup/restore belong to `G01`. |
| **K** | Automated transport trace & integrated acceptance evidence (`C4-1`, `A6_INT_01`, `A5_R1_Q02`, `P5_ACTUAL_IMPORT`) | `ContinuousRuntime.observations`, `RuntimeCounters`, broker journal logs, JUnit XML receipts | `test_f04_a5_a6_discharge.py` (10), `test_f04_reuse_predicates.py` (10), `test_f04_trust_consumption.py` (10), `tests/f04_a06_binding.py` | **Prior CP03 traces:** `ACCEPTED_PRIOR_EQUIVALENT_EVIDENCE`<br>**Connected D57 integrated CP04 trace:** `BLOCKED_BY_RUNTIME_AUTHORIZATION`<br>**Governance/Reuse closures:** `BOUNDED_IMPLEMENTATION_GAP` | Connected D57 integrated execution blocked on Central A06 binding (`A06_OLD_BINDING_REFUSAL=VERIFIED`). Retains `A6_INT_01`, `A5_R1_Q02`, `P5_ACTUAL_IMPORT=PENDING`, `RT02`, `A2`, `A4`. |

---

## 3. Summary of Exact CP04 Entry Blockers & Next Authorized Steps

1. **Runtime Authorization Gate (`BLOCKED_BY_RUNTIME_AUTHORIZATION`):**
   - P1 cold recovery succeeded completely on `/home/user/p1-runtime-d57` and `/home/user/p1-broker-d57` (`FULL_COLD_RUNTIME_QUALIFIED`, `1052` exported files).
   - `tests/f04_a06_binding.py` remains untouched and bound to absent D53; old-binding refusal against D57 is verified. Central authorization is required before updating `tests/f04_a06_binding.py` to the D57 tuple or certifying connected integrated CP04 runs.
2. **Bounded Implementation & Policy Gaps Carried Into CP04 (`BOUNDED_IMPLEMENTATION_GAP`):**
   - **Connected camera `capture_status` admission (`CAPTURE_ADMISSION_BLOCKER`):** `iot/f04_transport.py::INBOUND_DELIVERY_KINDS`, F02 ingress, and `iot/f03_contracts.INTENTS` omit `capture_status` / `capture_request` connected admission (kept strictly distinct from G03 JPEG upload/R5 inference).
   - **Nighttime ventilation policy confirmation (`C4-2` / `VENTILATION_FINDING.md`):** Policy confirmation required before any integrated CP04 acceptance relying on nighttime window movement; inaccurate historical docstring citing `test_B_nighttime_ventilation_is_not_forced_open` remains preserved/noted.
   - **Owner accounting scalability (`OWNER_ACCOUNTING_COST_RESIDUAL`):** `O(N)` scaling measured open (`D54-C`); excluded from CP03 and open for integrated scalability review.
   - **Cross-lane reuse predicates:** `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE`, `A5_R1_Q02=NOT_CLAIMED_BY_CP03`, `P5_ACTUAL_IMPORT=PENDING` (`P5_OFFICIAL_ADVANCEMENT=NOT_AUTHORIZED`).
3. **Explicitly Deferred Out-of-Scope Work (`NOT_APPLICABLE_WITH_EXACT_REASON`):**
   - Real ESP32 / ESP32-CAM hardware & C/C++ firmware (`M4-B`/`M4-C`, Gate FULL), real Flutter client (`M4-A`, Gate FULL), real HTTPS JPEG upload & R5 inference (`G03`), scheduler/alerts/modularity/J1–J6 staging (`G01`–`G06`), `F05`, physical actuation, and production security/deployment.
