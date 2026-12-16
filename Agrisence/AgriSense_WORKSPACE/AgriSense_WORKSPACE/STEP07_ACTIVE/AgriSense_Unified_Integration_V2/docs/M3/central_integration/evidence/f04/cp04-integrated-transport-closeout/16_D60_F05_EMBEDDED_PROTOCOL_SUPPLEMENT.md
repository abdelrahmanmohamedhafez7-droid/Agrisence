# D60-E Verified Embedded Protocol Supplement (F01–F05 Software Simulation Scope)

**Document ID:** `16_D60_F05_EMBEDDED_PROTOCOL_SUPPLEMENT`  
**Branch:** `arena/803721a2-agrisence`  
**Target Scope:** `BOUNDED_SOFTWARE_SIMULATION` (CPython `3.12.12`, Mosquitto `2.0.23`, `f04_identity_forward.so`, Paho MQTTv5 `2.1.0`, `iot/f01_contracts.py`..`iot/f04_*.py`).  
**Hardware / Physical Interoperability Boundary:** **NOT PHYSICAL HARDWARE QUALIFIED** — physical MCU toolchains (`xtensa-esp32-elf-g++`, `idf.py`, `arduino-cli`, `platformio`), desktop C++, Dart/Flutter, physical sensors, physical relays, and physical broker deployments are **NOT VERIFIED** (see §9).

---

## 1. Exact Protocol Versions & Strict Version Selection

| Version String | Structural Role | Selection Rule |
|---|---|---|
| Legacy `iot/contracts.py` `1.0` | Historical non-envelope telemetry schema | Separate legacy interface; never mixed with F01 envelopes. |
| `f01-msg/1.0` | Generic D1/D2 command/result envelopes, nullable scopes | Default only when `expected_protocol_version` is omitted; offline compatibility preserved. |
| `f01-msg/2.0` | Typed pump/window commands, v2 results, camera cap (`15 MiB`), scoped resources | Explicit caller selection (`expected_protocol_version='f01-msg/2.0'`). Retains v2 stop-result limitation. |
| `f01-msg/3.0` | Active F04/F05 connected protocol: `result_kind` (`pump_run` \| `pump_stop` \| `window_set_state`) + `operation_evidence` stream | **Mandatory** for F04/F05 gateway/device boundaries (`expected_protocol_version='f01-msg/3.0'`). |

**Normative Rule:** Version negotiation and automatic upgrade/downgrade are **forbidden**. Cross-version correlation and mismatched `protocol_version` fail closed (`ContractRejected`).

---

## 2. Wire Framing, Transport, Security & Identity Architecture

1. **JSON Framing (`iot/f01_contracts.py`):**
   - Strict UTF-8 JSON object `{"session_id": <str>, "content": <object>, "sha256": <64-hex>}`.
   - Maximum raw payload size: `MAX_DOCUMENT_BYTES = 65536` bytes. Duplicate keys, lone surrogates, NaN/Infinity, and unsafe integer rounding are rejected before schema projection.
   - `sha256` = lowercase hex SHA-256 of **RFC 8785 (JCS)** canonical bytes of `content` **only** (outer `session_id` excluded from digest so session-preserving correlation remains deterministic).
   - Required `content` envelope fields: `protocol_version`, `mode` (`simulation` | `production`), `environment`, `node_id`, `boot_id`, `direction` (`up` | `down`), `stream`, `sequence` (non-negative integer), `event_id`, `kind`, `binding_revision` (positive integer), `sent_at` (explicit UTC/offset timestamp), `body`.
2. **MQTTv5 + mTLS + Broker Forwarding Plugin (`iot/f04_mqtt_adapter.py`, `iot/f04_principal.py`, `f04_identity_forward.so`):**
   - Transport protocol: `MQTTv5`, `TLSv1.2+` mutual TLS (`ca_cert`, device/gateway client certs), `qos=1`, `retain=False`. Downlink commands set `MessageExpiryInterval` clamped to command expiry.
   - Topic namespace:
     - Uplink (`device -> broker`): `agrisense/up/{node_id}` (`telemetry`, `heartbeat`, `ack`, `result`, `operation_evidence`).
     - Downlink (`gateway -> broker`): `agrisense/down/{node_id}` (`command`).
     - Broker-forwarded trusted namespace (`broker plugin -> authorized subscriber`): `f04/trusted/{source_topic}`. Direct client writes to `f04/trusted/#` are denied by broker ACL.
   - Identity binding chain: TLS client CN/subject (`device-one`, `device-two`) -> Mosquitto `f04_identity_forward.so` trusted envelope (`publisher`, `source_topic`, `retain`, `payload`) -> `BrokerVerifier` + `EnrollmentMapping` (`principal_ref`, `credential_version`, `environment`, `node_id`, `device_id`, `credential_id`, optional `synthetic_measurement_source`) -> `derive_f02_principal` -> F02 `Registry` / `Sessions` + active `Binding` -> `Gateway._coordinator.admit_under_lease(...)`.
   - Payload claims (`node_id`, `device_id`, `session_id`) are **never** trusted as authentication; they must match both the broker-forwarded principal and current F02 authority under exclusive node lease.

---

## 3. Validated `f01-msg/3.0` Wire Message Examples

All examples below are taken verbatim from verified F01 contract artifacts (`tests/fixtures/f01_e2r1/positive.json` verified under `validate_message(..., expected_protocol_version='f01-msg/3.0')` and `MainNodeSimulator`/`CameraNodeSimulator` encoders) with exact RFC 8785 JCS `sha256` digests:

### 3.1 Telemetry (`direction="up"`, `stream="telemetry"`, `kind="telemetry"`)
```json
{
  "session_id": "session-1",
  "content": {
    "protocol_version": "f01-msg/3.0",
    "mode": "simulation",
    "environment": "lab-sim",
    "node_id": "sim-main-1",
    "boot_id": "boot-1",
    "direction": "up",
    "stream": "telemetry",
    "sequence": 7,
    "event_id": "evt-7",
    "kind": "telemetry",
    "binding_revision": 3,
    "sent_at": "2026-01-02T10:00:00Z",
    "body": {
      "readings": [
        {
          "channel_id": "sim-air-t",
          "value": 25,
          "unit": "°C",
          "quality": "ok",
          "provenance": "synthetic_fixture",
          "observed_at": "2026-01-02T10:00:00Z"
        }
      ]
    }
  },
  "sha256": "1268ab89aeff9908833eb35dcb4f8c328e1cbb078d4f0ab270be269f02995f84"
}
```

### 3.2 Heartbeat (`direction="up"`, `stream="heartbeat"`, `kind="heartbeat"`)
```json
{
  "session_id": "session-1",
  "content": {
    "protocol_version": "f01-msg/3.0",
    "mode": "simulation",
    "environment": "lab-sim",
    "node_id": "sim-main-1",
    "boot_id": "boot-1",
    "direction": "up",
    "stream": "heartbeat",
    "sequence": 0,
    "event_id": "evt-heart-0",
    "kind": "heartbeat",
    "binding_revision": 3,
    "sent_at": "2026-01-02T10:00:00Z",
    "body": {
      "status": "online",
      "firmware_version": "sim-1"
    }
  },
  "sha256": "f5c5a368c8f780588d34649ec37cfd371df49d1bbf5282f2517206761b72e915"
}
```
Allowed `status` values: `"online"`, `"degraded"`, `"offline"`, `"unknown"`.

### 3.3 Pump Run Command, ACK, Run Result, Stop Command, Stop Result & Operation Evidence
- **Pump Run Command (`kind="command"`, `intent="run"`):**
```json
{
  "session_id": "session-1",
  "content": {
    "protocol_version": "f01-msg/3.0",
    "mode": "simulation",
    "environment": "lab-sim",
    "node_id": "sim-main-1",
    "boot_id": "boot-1",
    "direction": "down",
    "stream": "command",
    "sequence": 1,
    "event_id": "evt-sim-main-1-command-1",
    "kind": "command",
    "binding_revision": 3,
    "sent_at": "2026-01-02T10:00:00Z",
    "body": {
      "command_id": "sim-c-p",
      "operation_id": "sim-op-sim-c-p",
      "operation_version": 1,
      "resource_type": "pump",
      "resource_key": "v1:[\"demo-farm\",\"demo-plot\"]",
      "intent": "run",
      "expires_at": "2026-01-02T10:01:00Z",
      "parameters": {"authorized_runtime_s": 20.0}
    }
  },
  "sha256": "f35cbdeb03726136c139e796489705184dc9c781e4be1629f306efd07de0a121"
}
```
- **Pump Stop Command (`kind="command"`, `intent="stop"`, `parameters={}`):**
```json
{
  "session_id": "session-1",
  "content": {
    "protocol_version": "f01-msg/3.0",
    "mode": "simulation",
    "environment": "lab-sim",
    "node_id": "sim-main-1",
    "boot_id": "boot-1",
    "direction": "down",
    "stream": "command",
    "sequence": 4,
    "event_id": "evt-sim-main-1-command-4",
    "kind": "command",
    "binding_revision": 3,
    "sent_at": "2026-01-02T10:00:25Z",
    "body": {
      "command_id": "sim-c-p-stop",
      "operation_id": "sim-op-sim-c-p",
      "operation_version": 2,
      "resource_type": "pump",
      "resource_key": "v1:[\"demo-farm\",\"demo-plot\"]",
      "intent": "stop",
      "expires_at": "2026-01-02T10:01:00Z",
      "parameters": {}
    }
  },
  "sha256": "dcd2863875748c764ba815df7528d882aa4ca4ca260bbb0a24144873e3c8b6c4"
}
```
- **Pump Stop State Result (`kind="result"`, `result_kind="pump_stop"`, carries NO water volume):**
```json
{
  "session_id": "session-1",
  "content": {
    "protocol_version": "f01-msg/3.0",
    "mode": "simulation",
    "environment": "lab-sim",
    "node_id": "sim-main-1",
    "boot_id": "boot-1",
    "direction": "up",
    "stream": "result",
    "sequence": 6,
    "event_id": "evt-sim-main-1-result-6",
    "kind": "result",
    "binding_revision": 3,
    "sent_at": "2026-01-02T10:00:30Z",
    "body": {
      "command_id": "sim-c-p-stop",
      "command_sha256": "dcd2863875748c764ba815df7528d882aa4ca4ca260bbb0a24144873e3c8b6c4",
      "resource_type": "pump",
      "resource_key": "v1:[\"demo-farm\",\"demo-plot\"]",
      "outcome": "completed",
      "observed_at": "2026-01-02T10:00:30Z",
      "evidence": {
        "source": "synthetic_fixture",
        "quality": "unknown",
        "reported_state": "stopped",
        "evidence_timestamp": "2026-01-02T10:00:10Z",
        "provenance": "synthetic_fixture",
        "synthetic": true
      },
      "result_kind": "pump_stop"
    }
  },
  "sha256": "1f34c332d3104f3652d905fe30fc1631b5a38d78df37a4457e4d958691afed11"
}
```
- **Pump Operation Evidence (`kind="operation_evidence"`, separate authenticated measurement message):**
```json
{
  "session_id": "session-1",
  "content": {
    "protocol_version": "f01-msg/3.0",
    "mode": "simulation",
    "environment": "lab-sim",
    "node_id": "sim-main-1",
    "boot_id": "boot-1",
    "direction": "up",
    "stream": "operation_evidence",
    "sequence": 1,
    "event_id": "evt-operation-evidence-1",
    "kind": "operation_evidence",
    "binding_revision": 3,
    "sent_at": "2026-01-02T10:00:30Z",
    "body": {
      "operation_id": "sim-op-sim-c-p",
      "operation_version": 3,
      "resource_type": "pump",
      "resource_key": "v1:[\"demo-farm\",\"demo-plot\"]",
      "observed_at": "2026-01-02T10:00:30Z",
      "evidence": {
        "source": "synthetic_fixture",
        "quality": "unknown",
        "delivered_ml": 25,
        "flow_ml_per_min": 100,
        "evidence_timestamp": "2026-01-02T10:00:30Z",
        "calibration_provenance": "synthetic_fixture",
        "synthetic": true,
        "execution_duration_s": 15
      }
    }
  },
  "sha256": "c74584c64a7b8c85ea7e9c76932916f873f60d57c4c0cf3420ee4d7d866f32bf"
}
```

### 3.4 Window A/B Command, ACK & Result
- **Window A Command (`resource_key='vent_v1:["demo-farm","demo-plot","a"]'`, `intent='set_state'`):**
  - `command_window_a`: `sha256: 7ad0f557eec64ae863d07fd6fa9aaaf0fc15378584729354218b566d6687f142`, `parameters: {"desired_state": "open"}`.
  - `ack`: `body: {"command_id": "sim-c-a", "command_sha256": "7ad0f557eec64ae863d07fd6fa9aaaf0fc15378584729354218b566d6687f142", "status": "received"}`, `sha256: a7f702400cd78d2a5bbae7a9302ff295db490410d88a5e9b858ad2305fe87f6b`.
- **Window B Command & Result (`resource_key='vent_v1:["demo-farm","demo-plot","b"]'`):**
  - `command_window_b`: `sha256: e5df98cce390c9af87926cdf388822340aaafa952343eb0d3a38cd29fcf67374`, `parameters: {"desired_state": "closed"}`.
  - `result_window_b`: `result_kind: "window_set_state"`, `reported_state: "closed"`, `reported_quality: "uncertain"`, `sha256: e86c6d797234d7462969c9f1e3d016d3ac7de99979cb693064e284ccef389f71`.

### 3.5 Camera Capture & Image Upload (`f01-msg/3.0` Schema-Validated Only — Connected Admission Blocked at G03)
- `capture_request` (`sha256: 4fdad5af9903890d1f21f95ab2dd2f2c3ab6a87ae2b894cfbb0f2fa0b4af6285`), `capture_status` (`sha256: c038b27c27792e6788ad740897efbe689af4c0b7330ac871810ad79dcb9b3869`), `image_upload` (`<= 15 MiB`, `sha256: f5f721f3c84a87c597a241ed1f313afc86eab8add7b4ef232081c05440323069`), `image_receipt` (`sha256: 09992b2bb3e24cb32a809259ef42bbef7184610b9ea2fa8740b9b82cde80498e`).

---

## 4. Main Node 15-Channel Telemetry & Heartbeat Semantics

`iot/f04_main_node.py` (`MainNodeSimulator`) produces deterministic synthetic telemetry over `15` fixed channels with explicit per-channel units and no silent missing-channel substitution (`DegradedObservation` preserves missing/degraded markers explicitly):

| Channel ID | Nominal (`NOMINAL`) | Unit | Channel ID | Nominal (`NOMINAL`) | Unit |
|---|---:|---|---|---:|---|
| `temperature` | `21.5` | `°C` | `soil_phosphorus` | `22.0` | `mg/kg` |
| `humidity` | `55.0` | `%` | `soil_potassium` | `180.0` | `mg/kg` |
| `pressure` | `1013.0` | `hPa` | `illuminance` | `12000.0` | `lux` |
| `soil_moisture` | `32.0` | `%VWC` | `raw_adc` | `410` | `count` |
| `soil_temperature` | `19.0` | `°C` | `flow_pulses` | `0` | `count` |
| `soil_ph` | `6.4` | `pH` | `float_low` | `0` (`bool`) | `bool` |
| `soil_ec` | `1.2` | `mS/cm` | `float_high` | `0` (`bool`) | `bool` |
| `soil_nitrogen` | `45.0` | `mg/kg` | | | |

---

## 5. Pump 5-Stage Authority & Accounting Model (Never Collapsed)

The F04/F05 connected pump path strictly separates five states that must **never** be conflated:

1. **Command Dispatch (`outbox -> broker`):** `Gateway.issue_command` -> `f03_outbox.claim_specific` -> `Gateway.dispatch_claimed` publishes to `agrisense/down/{node_id}` and correlates `DomainLinkStore`. **Effect on water delivered:** `0.0 mL`.
2. **Device Execution (`pump_run`):** `DeviceMqttReceiver` validates `f04/trusted/...` downlink, invokes `SimulationProtectionLoop.consume_if_healthy`, updates `DurablePumpReceiver` (`running`), and publishes `ack` + `result` (`pump_run`). Domain transitions to `simulated_running`. **Effect on water delivered:** `0.0 mL` (ACK is never completion; `running` is not water).
3. **Connected STOP & STOP ACK/Result:** `Gateway.issue_command(intent='pump_stop')` + `admit_reserved_stop_publication` / `consume_reserved_stop_publication` -> device stops and emits `ack` + `result` (`pump_stop`, `reported_state='stopped'`). Domain transitions to `awaiting_confirmation` with immutable `pump_stop_receipt_provenance`. **Effect on water delivered:** `0.0 mL`.
4. **Authenticated Wire-Origin Measurement (`operation_evidence`):** Device publishes `operation_evidence` over mTLS MQTT; `Gateway` verifies enrolled `SyntheticMeasurementSource` matching the device's `EnrollmentMapping` and journal (`pump_measurement_provenance`), rejects forged/tampered/wrong-credential/wrong-source/missing-duration payloads.
5. **Durable Confirmed Accounting (`PumpSimulation.accounting_for_resource`):** Only verified `operation_evidence` transitions `awaiting_confirmation -> confirmed` and debits `delivered_today_ml`. Exact wire replays (`duplicate`), contradictory observations (`conflict`), failed/expired operations (`failed`), and unconfirmed runs leave `delivered_today_ml` conserved.

---

## 6. Dual-Window A/B & Weather Interlock Boundaries

- Resource keys are lane-scoped: `vent_v1:["<farm>","<plot>","a"]` vs `vent_v1:["<farm>","<plot>","b"]`. Window A state transitions never mutate Window B.
- **Daytime & Weather Policy (`C4-2`):** `evaluate_vent_decision` and `VentSimulation.create_operation` enforce rain/wind interlocks (`weather_safety.hazard_state == 'adverse'` -> `status == 'blocked'`, `safe_to_move is False`, `VentSimulationError`) and minimum dwell (`> 600s` before closing on temperature drop). Nighttime ventilation policy remains explicitly preserved as an open policy boundary (`C4-2_NIGHTTIME_VENTILATION_POLICY_BOUNDARY`).

---

## 7. Camera Node Boundaries (`G03` Open Obligation)

- `CameraNodeSimulator` (`n2`, independent `boot_id='cb1'`, `session_id='cs1'`, `device-two` certificate) emits live `f01-msg/3.0` heartbeats over `agrisense/up/n2` admitted concurrently with `n1` (`test_F05_01`).
- **Explicit Refusal Boundary (`CAPTURE_ADMISSION_BLOCKER` in `iot/f04_camera_node.py`):** While `F01` defines `capture_request`/`capture_status`/`image_upload`/`image_receipt`, `INBOUND_DELIVERY_KINDS` in `iot/f04_transport.py` intentionally excludes `capture_status`, F02 ingress has no capture table, and `iot/f03_contracts.INTENTS` excludes capture intents. Connected durable capture admission remains **`UNSUPPORTED_G03_CLEANLY_REFUSED`**.

---

## 8. Simulation Reproduction & Runtime Recovery Instructions

1. **Cold Runtime Recovery (Required When `/home/user/p1-{runtime,broker,evidence}-d57` Are Absent):**
   ```bash
   /usr/bin/python3 -B scripts/parallel/p1-runtime/recover_runtime.py recover \
     /home/user/p1-runtime-d57 \
     --cold \
     --broker /home/user/p1-broker-d57 \
     --evidence /home/user/p1-evidence-d57 \
     --entry f2b79f4580686f2c9b71614b335bb06bd35d9e1f
   ```
   Verify `C13_FINGERPRINT == f6b3cdf783e4d764e65c68bdb23c9d4f4c755d88cfd5f47492a5a1706c152ee6` and `tests/test_f04_d40_a06_binding.py` passes `10/10` with `tests/f04_a06_binding.py` untouched (`a0ddc6071c9699fd7a40af7a65571ca4c92dc2f8`).
2. **Mandatory Environment Exports:**
   ```bash
   export PYTHONDONTWRITEBYTECODE=1
   export LD_LIBRARY_PATH=/home/user/p1-runtime-d57/deps/lib:/home/user/p1-runtime-d57/deps/lib64
   export PATH="/home/user/p1-broker-d57/mosquitto-2.0.23/src:$PATH"
   export PYTHONPATH="$PWD:$PWD/tests:/home/user/p1-broker-d57/client/lib/python3.12/site-packages"
   export F04_MOSQUITTO=/home/user/p1-broker-d57/mosquitto-2.0.23/src/mosquitto
   export F04_PLUGIN_DIR=/home/user/p1-broker-d57
   ```
3. **Run F05 Integrated Campaign (`4` tests including `test_F05_04`):**
   ```bash
   /home/user/p1-runtime-d57/venv/bin/python -B -m pytest \
     tests/test_f05_d60_integrated_campaign.py -v
   ```
4. **Database Isolation:** Always use `scripts/f02_b3_2_runtime/isolated_pytest.py` or set `AGRISENSE_DB_PATH` outside the repository so `data/agrisense_state.sqlite3` is never created inside the repo tree.

---

## 9. Simulation vs Physical Device Interoperability Matrix

| Target / Environment | Verification Status | Exact Qualification & Required Physical Evidence |
|---|---|---|
| **CPython `3.12.12` + Loopback Mosquitto `2.0.23` (`f04_identity_forward.so`)** | `VERIFIED_BOUNDED_SIMULATION` (when P1 runtime present) | `SyntheticMeasurementSource`, `DurablePumpReceiver`, `MainNodeSimulator`, `CameraNodeSimulator`, `VentSimulation` (`synthetic=True`). |
| **Node `v22.22.3` JCS Reference** | `VERIFIED_JCS_VECTORS_ONLY` | Verified RFC 8785 canonical bytes & SHA-256 on F01 v1/v2 vector sets; not a strict F01 parser. |
| **Desktop C/C++** | `NOT_VERIFIED` | No verified C++ strict JSON/RFC 8785 parser or mTLS/MQTTv5 integration suite executed. |
| **ESP32 / Physical MCU (`MainNode`, `ESP32-CAM`)** | `NOT_VERIFIED` | `xtensa-esp32-elf-g++`, `idf.py`, `arduino-cli`, `platformio` absent; zero MCU firmware or hardware bench runs. Requires on-target RFC 8785/SHA-256 byte tests, TLS client cert provisioning, hardware watchdog & calibrated flow-sensor certification. |
| **Dart / Flutter Mobile** | `NOT_VERIFIED` | `dart`/`flutter` absent; REST v2 OpenAPI is an offline mock only (`M3_F_F01_E2_R1_FINAL_CONTRACT_EVIDENCE.md`). |
| **Physical Actuators / Relays / Field Broker** | `NOT_VERIFIED` (`PROHIBITED_IN_SIMULATION`) | Physical GPIO, relays, valves, and production MQTT broker clusters remain unexercised and explicitly out of simulation scope. |
