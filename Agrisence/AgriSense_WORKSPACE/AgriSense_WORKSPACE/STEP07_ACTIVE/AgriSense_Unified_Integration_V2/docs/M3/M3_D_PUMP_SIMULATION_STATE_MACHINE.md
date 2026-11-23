# M3-D — Pump Simulation State Machine

**Status:** implemented (software-only; no actuation)
**Companion:** `M3_D_IRRIGATION_ARCHITECTURE.md`

---

## 1. States

```
         create
  [∅] ─────────────► command_created
                          │ acknowledge
                          ▼
                  command_acknowledged
                          │ start
                          ▼
                  simulated_running
                          │ stop
                          ▼
                 awaiting_confirmation ─── confirm ───► confirmed (TERMINAL)
                          │                            ▲
                          ▼                            │
                        (any non-terminal) ──── fail ──┤
                          ▼                            │
                        cancel ───► cancelled (TERMINAL)
                          │
                          └──── fail ───► failed (TERMINAL)
```

| State | Meaning | Physical meaning |
|---|---|---|
| `command_created` | Reservation made from remaining capacity; no command sent | NONE |
| `command_acknowledged` | Receipt recorded; no execution | NONE |
| `simulated_running` | Simulated request entered running; `simulated_pump_running=True` | NONE — no pump is running |
| `awaiting_confirmation` | Stopped in software; compatible evidence expected | NONE — no delivery evidence yet |
| `confirmed` | Simulated feedback established delivery within tolerance | NEVER a physical delivery |
| `failed` | Error or timeout; reservation is NEVER released | NONE |
| `cancelled` | Operator cancelled; reservation is never silently released | NONE |

## 2. Transition rules

| From | Event | To |
|---|---|---|
| command_created | acknowledge | command_acknowledged |
| command_created | fail | failed |
| command_created | cancel | cancelled |
| command_acknowledged | start | simulated_running |
| command_acknowledged | fail | failed |
| command_acknowledged | cancel | cancelled |
| simulated_running | stop | awaiting_confirmation |
| simulated_running | fail | failed |
| simulated_running | cancel | cancelled |
| awaiting_confirmation | confirm | confirmed (if evidence is compatible) / failed (if flow fault) |
| awaiting_confirmation | fail | failed |
| awaiting_confirmation | cancel | cancelled |
| (terminal) | any | rejected (409) |

## 3. Event identity and replay semantics

- Lifecycle records use the **event-id** as the global key (mirrors M3-C
  confirmed-dose idempotence).
- A repeated identical event (same id + scope + payload) is a duplicate
  (200, `duplicate: true`).
- A repeat event with a different payload is a conflict (409, nothing mutated).
- `expected_version` MUST match the current version; stale versions are rejected (409).
- `farm`/`plot` on the call MUST match the operation's scope (else 422).
- Each transition advances the op version by 1.

## 4. Lazy timeout detection

No always-running physical watchdog exists. Timeouts are detected **lazily on
advance or query**:

| State | Timeout |
|---|---|
| command_created | 300s |
| command_acknowledged | 300s |
| simulated_running | **op-specific `authorized_runtime_s` deadline (started_at + authorized runtime) — never a fixed 600s value** |
| awaiting_confirmation | 900s |

On detection, an append-only `fail`/`timeout` event is recorded (deterministic id
`timeout:{operation_id}:{version}`, never replays) and the op becomes `failed`
with `reservation_ml → uncertain_ml` (conservative; never disappears).

## 5. Confirm evidence contract

Required: `delivered_ml` (finite > 0), `timestamp` (timezone-aware, after the most
recent operation event, not future), `calibration_provenance`
(`synthetic_fixture` or `unverified`; verified physical calibration is out of scope).

- `synthetic_fixture` requires `evidence.synthetic == true`.
- A tolerance window (default 15%) — under- or over-delivery beyond tolerance →
  the op becomes `failed` (never `confirmed`), reservation becomes `uncertain_ml`.

## 6. Non-goals

- No real pump command, no GPIO, no serial/Modbus/MQTT/ESP32 firmware, no relay, no actuation.
- No M3-E/M3-F/M3-G/M4 responsibilities.
- No production irrigation authorization.
- No fabricated calibration evidence.
