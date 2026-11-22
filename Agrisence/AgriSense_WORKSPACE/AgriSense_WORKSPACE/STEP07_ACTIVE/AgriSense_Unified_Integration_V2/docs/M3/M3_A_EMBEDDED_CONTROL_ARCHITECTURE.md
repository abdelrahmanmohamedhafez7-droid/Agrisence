# M3-A — Embedded Control Architecture Assessment

**Baseline:** `a7393fb` (M2 evidence commit; code `5124748`; see acceptance report section 11 for run-by-run test logs)
**Date:** 2026-11-22 (UTC)
**Status:** Audit only. No hardware is connected. No simulation-as-production
claim. No actuation.

## 1. System boundary today

```
[ Sensors ] ──► [ ESP32 adapter ] ──► [ Backend unified workflow ]
                                            │
                      ┌─────────────────────┼─────────────────────┐
                      ▼                     ▼                     ▼
                [ Rules 1-4 ]       [ Rule 5 guidance ]   [ Persistence ]
                      │                     │                     │
                      ▼                     ▼                     ▼
                [ Advisory outputs ]  [ Nonchemical advice ] [ SQLite store ]
```

- **Production default adapter:** `DisabledESP32Adapter` — always offline;
  `ingest()`/`send_command()` raise `HardwareNotCommissioned`.
- **Simulation adapter:** `SimulatedESP32Adapter` — offline-only telemetry
  and heartbeat simulator; monotonic sequence + timestamp validation;
  heartbeat freshness evaluated at `status()` time; **never wired into**
  `/api/v1/cycle`, actuators, or persistent state (by deliberate design).
- **Telemetry contract:** `iot/contracts.py` — `TELEMETRY_SCHEMA_VERSION=1.0`,
  max 64 sensors, max 600s age, max 30s clock lead, freshness validated.

## 2. Current vent/control architecture (Rule 3)

Rule 3 (`rules/rule3_dynamic.py`) builds advisory actions:

```python
action = {"device": "vent", "desired_state": "open", "reason": ...,
          "executable": False, "blocked_by": [...]}
```

`_build_action` returns `executable=True` only when:
1. `settings.rule3.control_enabled is True` (not configured), AND
2. device is readable and healthy, AND
3. current state is known (`current_device_state_unknown` block if not), AND
4. current state matches expected (`unexpected_device_state` block), AND
5. `elapsed >= min_state_change_s` since last state change (anti-chatter, default 300s).

**Vent decision logic present today:**
- `temp == high` + outside temperature sufficiently cooler → `vent open` (cooling).
- `temp == low` + vent currently open → `vent closed` (heat loss prevention).
- `rh == high` + humidity ratio outside sufficiently drier (with temperature
  safety/anti-overcool interlocks) → `vent open` (dehumidification).
- Duplicate vent actions are deduplicated by `(device, desired_state)`.

**Gaps (do NOT silently assume these exist):**

| Gap | State | Current behavior |
|---|---|---|
| Hysteresis (wide/narrow band) | **Missing** | Only min-state-change interval (300s default); no band-width stickiness |
| Anti-chatter lock-out / dwell time | **Partial** | `min_state_change_s` (default 300s) only; no separate dwell window; no exponential backoff |
| Expiration / action timeout | **Missing** | No action expiry; actions persist until next evaluation |
| Acknowledgment / receipt | **Missing** | No `ack` contract for vent commands; `simulated_ack()` is test correlation only |
| Interlocks (independent safety) | **Missing** | No external hardware interlock verification; `requires_external_safety_interlocks=true` documented but unenforced |
| Failsafe / safe-state | **Missing** | No safe-state on comms loss; no watchdog |
| Manual override precedence | **Missing** | No manual/agenda-is-highest-priority rule |
| vent-stop/limit on automation | **Partial** | `min_state_change_s`; no per-device max-on-time or max-open-duration |

No hardware path is wired; the vent is never physically moved. `control_enabled`
is never set true in profiles.

**M3-E corrected target (owner-approved 2026-11-22):** a testable **software-only vent controller** — not only advisory wording — with: desired open/closed state; simulated reported state; temperature/humidity logic; outdoor conditions + safety gating; hysteresis; minimum dwell/transition intervals; anti-chatter; manual override precedence; command expiry, acknowledgment and result; fault handling + **hazard-dependent** safe-state policy; all hardware interfaces disabled. Hazard-dependent fail-safe means closing the vent is NOT always assumed safe (e.g., a critical high indoor temperature failure should fail toward cooling, not into a blind vent-close).

## 3. Pump / irrigation architecture (Rule 4)

**Greenhouse decision path** (`greenhouse_irrigation_decision`):
- Moisture start/stop/target thresholds (verified only; blocked otherwise).
- Dose calculation: `amount = min(dose_ml, daily_left, cycle_left)`, capped by
  `max_run_s`; flow `ml/min` → run seconds.
- Tank %-level low-tank protection (`low_tank_pct`, default 5%, explicit % unit required).
- Flow feedback check after a previous dose: `actual_flow_ml` + tolerance
  (15% default) — `flow_fault` if outside.
- Previous moisture response check: `min_response_pct` (0.5% default).
- State validation: `daily_used_ml`/`cycle_used_ml` finite non-negative;
  `irrigating` boolean; `last_dose_time` tz-aware + `last_dose_ml` positive.
- `pump_on=false` ALWAYS. `requires_external_safety_interlocks=true` ALWAYS.
- Wait-time gating after a previous dose; never silently re-dose.

**Open-field path** (`open_field_advice`):
- FAO-style: `ETc = ETo × Kc`; `net_irrigation = max(ETc - effective_rain, 0)`;
  `gross_liters = net_depth × area / efficiency`.
- Advisory only; **not wired into the unified workflow** (open-field monitor journey skips `rule4_irrigation`).
- No dose cycle, no tank interlocks, no flow feedback.

**M3-D corrected target (owner-approved 2026-11-22):** a **common Rule4-based irrigation decision architecture** usable in BOTH environments (greenhouse + open field) — not a standalone FAO-style estimate. Design includes: independence from successful climate-model execution; validated soil moisture, methods and crop/stage context; water-source abstraction (tank / network / supported alternative); tank interlocks only when applicable; last irrigation + authoritative persisted state; maximum dose / duration / daily-cycle limits + wait times; flow feedback + delivery confirmation when available; weather and rain effects only with appropriate evidence and validated rules; pump simulation with actual software state transitions; command acknowledgment + confirmation concepts; explicit distinction among recommendation / simulated command / receipt / execution / verified delivery; no physical actuation. The confirmed-dose ledger records an accepted dose — it is **not** proof that a future pump was physically controlled.

**Confirmed-dose ledger** (trusted adapter):
- `POST /api/v1/irrigation/confirmed-dose` (trusted-tokened) — records confirmed
  delivery in immutable event log; advances scoped irrigation state; duplicate
  event IDs are idempotent; out-of-order events do not roll back authoritative state.

**Gaps (do NOT silently assume these exist):**

| Gap | State | Current behavior |
|---|---|---|
| Pump runtime measurement / flow-meter integration | **Missing** (contract exists, no sensor) | `actual_flow_ml` supplied as runtime input; no live flow meter |
| Max run time | Present | `dose["max_run_s"]` enforced as hard cap |
| Daily/cycle limits | Present | enforced via `daily_used_ml`/`cycle_used_ml` |
| Open-field irrigation | **PARTIALLY_INTEGRATED** | FAO-style estimate only; not wired into the workflow |
| Tank-level feedback | Partial | static check; not a live flow sensor |
| Pump-on limits / vent limits | **Missing** | No max-on-time / min-off-time; no interlock beyond tank level |
| Pump state (on/off) persistence | Partial | `irrigating` boolean persisted; no flow-time measurement |

## 4. Desired vs reported state

**Today:**
- Rule 3/Rule 4 return `desired_state` (e.g. `vent open`, `irrigate_recommended`)
  + `pump_on=False` + `requires_external_safety_interlocks=true`. Both are
  **advisory-only**; the backend never claims the physical actuator acted.
- No command IDs, no sequence numbers, no ack flow, no desired-vs-reported
  reconciliation, no durable command history. The only durable record is the
  **confirmed-dose event log** (immutable, scope-keyed).
- The `SimulatedESP32Adapter.simulate_ack(command_id)` returns
  `simulated_only` ack — test correlation only, not actuator acknowledgment.

**Required for the M3-F continuous embedded bidirectional communication layer** (owner-approved 2026-11-22 correction — a **working software simulation**, not a design document or empty transport gate; see Execution Plan):
- Periodic telemetry + heartbeat.
- Authenticated/scoped device identity design (mTLS or equivalent; farm/plot binding).
- Durable command/event ledger — idempotent by command_id; scope-keyed; immutable on conflict.
- Desired-vs-reported device state machine — rule output (desired) vs device (reported), reconciled by a watchdog.
- Command IDs + idempotency — duplicate command IDs return the cached outcome (no double-execution).
- Ack + execution feedback; retry, expiry and timeout.
- Duplicate + stale message rejection; stale-state rejection (>600s freshness window).
- Reconnect reconciliation + explicit safe-state.
- Watchdog + hazard-dependent safe-state (NOT blindly stopping the pump or closing the vent).
- Manual override precedence (human override blocks automatic commands).
- Pump + vent integration (desired-vs-reported across both).
- Process restart + lost-communication tests (heartbeat loss, reconnect, safe-state recovery).
- Simulation adapter for commissioning without hardware.
- **Real hardware connectivity remains deferred** until a separately approved integration stage.

## 5. Vent/actuation interlocks (what is NOT enforced)

By construction, Rule 3/Rule 4 never move the vent or pump. The
"requires_external_safety_interlocks" flag is a **documentation contract, not
a runtime check**. Required but absent:

- Independent hardware interlock verification (e.g., physical pressure switch,
  tank sensor fault state, manual emergency stop).
- Failsafe safe-state on comms interruption — **hazard-dependent**: NOT blindly
  closing the vent or stopping the pump (e.g., a critical high indoor
  temperature failure should fail toward cooling, not into vent-close).
- Manual override precedence (a human-selected override that blocks
  automatic commands).
- Watchdog timer that forces the hazard-dependent safe state on heartbeat loss.

## 6. Summary

The embedded control layer today is **software-only, simulation-only, never
actuatable**. It provides:
- A versioned telemetry contract (schema 1.0).
- A disabled (production) and a simulated (offline) ESP32 adapter.
- Advisory vent decision logic (Rule 3).
- Advisory irrigation decision logic (Rule 4) with dose limits, tank level
  and flow-feedback tolerance.
- A confirmed-dose ledger (trusted adapter).

Everything above is **advisory-only**. No physical actuation is possible,
and no production or field claim is made.

---

## 7. Simulation capabilities (what CAN be run today, honestly)

| Simulation | Mode | Reality check |
|---|---|---|
| ESP32 telemetry (offline) | `SimulatedESP32Adapter` | Heartbeat + monotonic sequence + freshness enforced in-memory; never wired to API; never an actuator |
| Rule 4 irrigation simulation | `services/rule4_simulation.py` | Software-only; double opt-in; provisional thresholds; `pump_on=false`; never production |
| Vent simulation | None today | No vent simulator exists (vent commands are advisory; no simulator). A vent simulation would be an M3 deliverable. |
| Six-journey TestClient | `scripts/capture_six_journey_evidence.py` | Offline, fixture-backed, not live HTTP, not real-model inference |
