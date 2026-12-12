# G7 — Connected Pump Lifecycle and Independent Windows A/B

**Gate:** G7 of F04 CP03 — continuous device lifecycle
**Status:** `GATE_PASSED` — with the camera blocker retained unchanged
**Artifacts:** `tests/test_f04_pump_connected.py` (5 controls, new),
`tests/test_f04_dual_window.py` (8 controls, new)

> Development checkpoint. `PHASE_COMPLETED=false`,
> `CENTRAL_ENGINEERING_ACCEPTED=false`, `FULL_RUNTIME_QUALIFICATION_PENDING=true`,
> `G8_REMAINING=true`.

This gate closes the four gaps Central identified in the published G4 evidence:

| Gap Central named | Closed by |
|---|---|
| authorized pump **stop** untested | `G7p_3` |
| **low-water** refusal untested | `G7p_4` |
| **flow-fault** handling untested | `G7p_5` |
| both independent **windows** unfinished | `G7_a`–`G7_h` |
| device **ACK/result** lifecycle not demonstrated | `G7p_1`, `G7p_2` |

---

## 1. Real delivery is observed, not inferred

Central's rule was: *do not treat an outbox `SENT` as completed device execution.*

`G7p_1` therefore opens a **device-side subscriber on the down topic** and reads the
command off the wire before consulting the outbox at all:

```
claim_next -> dispatch_claimed (outcome='dispatched')
          -> bytes observed on agrisense/down/{node}
          -> content.kind == 'command', direction == 'down'
          -> body.command_id == the claimed command
```

A durable `SENT` with no observable publication would fail this control.

`G7p_2` publishes the ACK **from the device certificate** and takes the delivery the
transport actually observed:

```
device.publish(agrisense/up/{node})  [broker]
  -> trusted plugin -> f04/trusted/...
  -> verifier -> TransportDelivery
  -> gateway.admit_receipt -> admit_connected_receipt
  -> resolves authority from the ledger, checks the ISSUED WIRE digest
  -> inbox row exists, ack_is_completion == False
```

The principal is never constructed by the test. It is whatever the broker's
authenticated connection context established.

## 2. What the pump lifecycle actually required

Driving the real `PumpSimulation` surfaced five domain contracts that the previously
published pump controls never reached, because they never advanced an operation past
`command_created`:

1. **The state machine is exact.** `command_created → command_acknowledged →
   simulated_running → awaiting_confirmation → confirmed`. Assertions use these names.
2. **Timeouts reconcile lazily against the real clock.** An operation prepared on a
   fixed past date is failed on first read (`timeout: ...`). The lifecycle is therefore
   driven on live time, on **one explicit instant advanced through the lifecycle** —
   the same discipline the accepted M3 pump suite uses.
3. **`start` requires fresh water-source evidence** (`evidence.water_source`). Without
   it the domain refuses — which *is* the low-water gate that `G7p_4` exercises
   separately through the audited `set_policy` path.
4. **Future-dated evidence is refused** (`source_fault_while_running: timestamp is in
   the future`). A projected stop instant is not evidence; the stop is timestamped at
   the real current time.
5. **Reported duration is checked against the recorded run within 10% relative
   tolerance**, and the confirm evidence must agree with the operation's own history.
   A fixture claiming 84 s against a recorded ~0 s run is refused — correctly.

None of this was worked around. Each is recorded because it is the domain enforcing
honesty, and a control that skipped it would have proved less than it claimed.

## 3. Water accounting and uncertainty

- `G7p_3` asserts a confirmed dose delivered `> 0` ml and that
  `reserved + delivered + uncertain` conserves.
- `G7p_4` asserts a **refused** low-water attempt reserves **nothing**.
- `G7p_5` asserts a **flow fault** never appears as cleanly delivered water: it is
  uncertain or it is zero, and never both uncertain and delivered.

Water is never derived from a pulse count. The pulse channel exists; no control reads a
litre value out of it.

## 4. Windows A and B through the real vent simulation

`tests/test_f04_dual_window.py` drives `services.vent_simulation.VentSimulation` — the
accepted services-domain lifecycle — with no test double.

| Control | Claim |
|---|---|
| `G7_a` | A and B resolve to **different resource keys** (not the same actuator) |
| `G7_b` | a change attempted on A does not advance B's version, and is refused for A |
| `G7_c` | position evidence is **synthetic**; no limit-switch channel exists in the inventory |
| `G7_d` | the night band (16–22 °C) is strictly below the day band (24–29 °C) |
| `G7_e` | operations are window-scoped; reading A's operation through B returns **None** (one controlled 404), and a windowed operation is unreadable without naming its window |
| `G7_f` | window identity is never silently defaulted; `'A'`/`' B '` normalize, `'c'`/`'both'`/`'0'` are refused |
| `G7_g` | **the accepted controller itself returns `recommend_open`** at night |
| `G7_h` | a lane with no confirmed history returns **`hold`**, not a movement |

### The nighttime-cooling finding, produced by the controller

This is not asserted from opinion. The accepted Rule 3 controller, given night, indoor
26 °C against the 16–22 °C night band, and outdoor 18 °C, returns:

```
status: recommend_open, desired: open
reason: temperature_high_with_cooler_outdoor:
        indoor 26.0°C >= 22.0°C; outside 18.0°C is sufficiently cooler (delta 1.0°C)
```

A blanket nighttime prohibition would contradict the shipped scientific profile. No
threshold was changed to obtain this; the profile was read.

`G7_h` pins the complementary rule: an uninitialized lane returns `hold` with
`desired_state` `None` and `hold: True` — unknown timing does not satisfy dwell.

## 5. Corrections made to earlier work

- `G7_e` first asserted that reading B's operation through A **raises**. It does not:
  the documented contract returns `None`, so a caller cannot learn whether another
  window's operation exists at all. The control now asserts the non-disclosure.
- `G7_h` first asserted `blocked`. The real answer is `hold`, which is more precise:
  "the state is unknown, do not move" is not "never". The assertion was corrected to
  the real status, including `hold: True` and `desired_state is None`.
- A hand-built irrigation block omitted `medium` and the domain refused it. The block
  is now **imported** from the accepted M3 suite, as the G4 pump controls already did.
- `simulated_context(...)` is refused for the broker environment by design
  (CP01 has no network authenticator). The ACK therefore goes through the broker and
  the CP02 attestation verifier is installed, rather than the principal being
  hand-built.

## 6. Results

```
tests/test_f04_pump_connected.py  5 passed in 3.35 s   (real broker)
tests/test_f04_dual_window.py     8 passed in 0.28 s   (isolated)
```

0 surviving brokers; database absent. Production sources byte-identical to their
pristine records (`f04_main_node.py 84adfdad…`, `f04_gateway.py 1a4d46e6…`,
`f04_runtime.py d5b6b807…`, `f04_camera_node.py 7d2fc2e7…`) — **no production module
was modified to make these pass.**

## 7. Camera blocker — unchanged, not claimed

The G5 blocker stands exactly as published: `capture_status` has no accepted durable
connected admission owner (`INBOUND_DELIVERY_KINDS` excludes it; no F02 capture path; no
F03 capture intent). The minimal amendment remains downstream **G03** work. **No
connected capture acceptance is claimed.**

## 8. Non-claims

- No physical actuation. `physical_pump_command` is not issued; the pump is simulated
  with `synthetic=True` evidence.
- The ACK is admitted and is **not** completion; `ack_is_completion` is asserted False.
- Windows A/B move nothing physical.
- `G7p_1` observes a real publication; it does not claim a device acted on it.
