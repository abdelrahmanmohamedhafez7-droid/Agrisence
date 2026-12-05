# D01 — Domain and source inventory for F03

**Checkpoint:** F03 CP01, design only
**Controlling milestone:** V4 §6.4
**Status:** `DESIGN_ONLY` — no executable F03 source exists, none is proposed by this package

Every reference below is to a file that exists in this checkout at `d434a132…`, with the
symbol name. Anything that does not exist yet is in the `PROPOSED` column and is named as
proposed, never as built.

---

## 1. Implemented — what F03 must **reuse**, not reimplement

F03's dependency is "reviewed command/operation design" and V4 §6.4 states plainly:
*reuse pump and dual-window services rather than copy their state machines*. Those services
already exist and are accepted.

### 1.1 Pump (irrigation) domain — `services/pump_simulation.py`

| Symbol | Line | Contract |
|---|---|---|
| `PumpSimulation` | 540 | the persistent simulation lifecycle owner |
| `TERMINAL_STATES` | 67 | `("confirmed","failed","cancelled")` |
| `NON_TERMINAL_STATES` | 68 | `("command_created","command_acknowledged","simulated_running","awaiting_confirmation")` |
| `resource_key(farm, plot)` | 153 | `v1:["<farm>","<plot>"]` |
| `resolve_effective_policy(conn, resource_key, dose)` | 413 | server-side policy resolution |
| `PumpSimulationError` | 114 | the domain's own error type |

Simulated deliveries are permanently marked simulated and are never written to
`irrigation_events`, which records measured physically-delivered water. **F03 must not
change this boundary**: a command ledger records *commands*, not water.

### 1.2 Dual-window vent domain — `services/vent_contracts.py`, `services/vent_simulation.py`

| Symbol | File:line | Contract |
|---|---|---|
| `VENT_WINDOW_IDS = ("a","b")` | `vent_contracts.py:60` | the two physical windows |
| `VENT_LEGACY_WINDOW = "legacy"` | `vent_contracts.py:61` | the pre-dual-window lane |
| `VENT_RESOURCE_KEY_PREFIX = "vent_v1:"` | `vent_contracts.py:65` | resource namespace |
| `validate_window(window)` | `vent_contracts.py:103` | strict; unknown/empty rejected, **never silently defaulted** |
| `vent_resource_key(farm,plot,window)` | `vent_contracts.py:124` | JSON-encoded identity |
| `VENT_COMMAND_STATUSES` | `vent_contracts.py:34` | 11 values, listed in D03 |
| `VentSimulation` | `vent_simulation.py:336` | the lifecycle owner |
| `create_operation` | `vent_simulation.py:2196` | **server-authoritative** command creation |
| `assess_operation_safety` | `:2618` | interlock / hazard assessment |
| `acknowledge_operation` | `:2898` | ACK |
| `start_operation` | `:2981` | running/moving |
| `mark_result_pending` | `:3175` | result reported, not yet confirmed |
| `confirm_result` | `:3258` | independent confirmation |
| `fail_operation` | `:3431` | terminal failure |
| `cancel_operation` | `:3543` | terminal cancel |
| `project_state` | `:941` | reported/desired projection |
| `state_version_for(conn, resource_key)` | `vent_simulation.py:3631` | monotonic state version |
| `VentContractError` | `vent_contracts.py:91` | contract error type |

The identity the code actually produces (measured, not transcribed):

```
PUMP_RESOURCE   = v1:["farm","plot"]
WINDOW_A        = vent_v1:["farm","plot","a"]
WINDOW_B        = vent_v1:["farm","plot","b"]
windowless      = vent_v1:["farm","plot"]        <-- legacy lane, NOT a window
```

### 1.3 Wire contracts — `iot/f01_contracts.py`

F03 introduces **no new wire protocol**. These exist and are the only message shapes F03
may bind to.

| Symbol | Line | Note |
|---|---|---|
| `PROTOCOL_VERSION = "f01-msg/1.0"` | 22 | |
| `PROTOCOL_VERSION_V2 = "f01-msg/2.0"` | 23 | |
| `PROTOCOL_VERSION_V3 = "f01-msg/3.0"` | 24 | the accepted F01 reference |
| `Command` | 186 | `command_id, operation_id, operation_version, resource, intent, expires_at` |
| `CommandV2` | 211 | adds typed `parameters` |
| `PumpRunParameters` | 196 | `authorized_runtime_s` |
| `PumpStopParameters` | 201 | — |
| `WindowStateParameters` | 206 | `desired_state` |
| `CommandAck` | 216 | `command_id, command_sha256, status` |
| `ResultEvidence` | 223 | `source, quality` |
| `CommandResult` | 229 | `command_id, command_sha256, resource, outcome, observed_at, evidence` |
| `CommandResultV3` | 265 | adds `result_kind` |
| `PumpResultEvidence` | 239 | `delivered_ml, flow_ml_per_min, evidence_timestamp, calibration_provenance, synthetic, execution_duration_s` |
| `WindowResultEvidence` | 249 | `reported_state, reported_quality, evidence_timestamp, provenance` |
| `PumpStateEvidence` | 257 | `reported_state, evidence_timestamp, provenance, synthetic` |

Note that `Command` **already carries `command_id`, `operation_id`, `operation_version` and
`expires_at`**, and `CommandAck`/`CommandResult` already echo `command_sha256`. The F01
contract anticipated correlation, expiry and integrity. F03's job is the *durable ledger*
that keeps those facts across restarts — not a second command vocabulary.

### 1.4 Node authority and session identity — F02-C

| Symbol | File:line |
|---|---|
| `node_authority(conn, *, environment, node_id)` | `iot/f02c_repository.py:153` |
| `channel_subjects(conn, *, environment, node_id)` | `iot/f02c_repository.py` |
| `claim_current` / `_claim_origin_disposition` | `iot/f02c_read.py` (as corrected in this checkpoint) |
| `f02c_policy_registry` | `iot/f02c_schema.py` (A04) |
| `f02c_device_claim` (`source_boot_id`, `source_sequence`) | `iot/f02c_schema.py` |

The `f02c_device_claim` shape is the precedent F03's ledger should follow for "which
observation produced this": an explicit `source_boot_id` / `source_sequence`, never a
timestamp match. A02's correction in this same checkpoint is the worked example of why.

### 1.5 Persistence substrate — `services/persistence.py`

`GreenhouseStore` is the accepted ledger schema. **F03 must not modify it** (authorized
scope excludes `GreenhouseStore` changes). If F03 later needs durable command state, the
design in D04 recommends a *separate* store, and says so explicitly.

---

## 2. Proposed — what does not exist yet

Nothing in this section is implemented. No file, table or function below exists in the
tree; naming them is necessary to describe a design, not to claim progress.

| Proposed | Purpose | Gate |
|---|---|---|
| `f03_command_ledger` | durable command record: identity, authority, expiry, disposition | requires F03 implementation authorization |
| `f03_command_outbox` | at-least-once delivery intent | same |
| `f03_operation_inbox` | idempotent ACK/result ingest | same |
| `f03_dispatch_attempt` | attempt history for retry/reconnect accounting | same |
| `command_submit(...)` | server-side admission of a command intent | same |
| `dispatch_once(...)` | one outbox dispatch pass | same |
| `ingest_ack(...)` / `ingest_result(...)` | idempotent inbox handlers | same |
| `reconcile_on_start(...)` | restart reconciliation at each boundary | same |

`F03_EXECUTABLE_SOURCE_CHANGES = 0` for this checkpoint. This document does not authorize
any of them.

---

## 3. Inventory of what is genuinely *missing* today

Stated so the design does not solve a problem that is not there, and does not skip one that
is:

1. **No durable command record.** `VentSimulation.create_operation` and the pump lifecycle
   persist their *operations*, but there is no row that says "this command was authorized
   for this device, expires at this instant, and has been dispatched N times". A restart
   loses dispatch state.
2. **No outbox.** Dispatch today is a direct call. If the process dies between authorization
   and transmission, the command is neither sent nor recorded as unsent.
3. **No inbox dedup.** `CommandAck` and `CommandResult` carry `command_id` and
   `command_sha256`, but nothing durably deduplicates a redelivered ACK. QoS1 duplicates
   are expected (V4 §6.5).
4. **No cross-restart reconciliation.** Nothing on startup asks "which authorized commands
   were never dispatched or never acknowledged, and are they still valid?".
5. **No device-identity separation in a command record.** The domain services key on
   *resource*; the command must additionally name *which device* is expected to act, and
   those are different things.

Items 1–5 are the entire scope of F03. Nothing else is proposed.
