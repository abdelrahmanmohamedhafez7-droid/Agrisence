# G5 — Separate Camera-Node Simulator

**Gate:** G5 of F04 CP03 — continuous device lifecycle
**Status:** `GATE_PASSED_WITH_RECORDED_BLOCKER` — camera node implemented; capture admission blocked and recorded
**Device:** ESP32-CAM AI-Thinker + OV2640 (HW-624)

> Development checkpoint. `DEVELOPMENT_CHECKPOINT=G5`, `PHASE_COMPLETED=false`,
> `CENTRAL_ENGINEERING_ACCEPTED=false`, `FULL_RUNTIME_QUALIFICATION_PENDING=true`,
> `G6_G8_REMAINING=true`.

---

## 1. What was built

| Artifact | Purpose |
|---|---|
| `iot/f04_camera_node.py` | `CameraNodeSimulator`, `CameraRefused`, `validate_camera_round_trip`, `CAPTURE_ADMISSION_BLOCKER` |
| `tests/test_f04_camera_node.py` | 10 controls: `G5_a`–`G5_j` (9 isolated, 1 real-broker) |

The camera is an **independent device**, not a view of the controller: its own node
identity, own credential, own boot, own session, own stream sequences. Its frames are
built against the **frozen** F01 contract (`capture_status` with
`capture_id` + `status`) and validated with F01's own validator — no new camera
contract was invented, and no status outside F01's four was added.

## 2. Results

```
tests/test_f04_camera_node.py .......... 10 passed in 18.93 s   (broker environment)
```

| Control | Claims | Result |
|---|---|---|
| `G5_a` | camera identity is its own; emitting does not perturb the main node's counters | PASS |
| `G5_b` | reconnect continues the sequence; boot replacement resets it | PASS |
| `G5_c` | the camera heartbeat validates against frozen F01 | PASS |
| `G5_d` | a `capture_status` answers the `capture_request` it corresponds to; a different capture id is refused | PASS |
| `G5_e` | the camera cannot widen F01's `capture_status` vocabulary | PASS |
| `G5_f` | a duplicate capture id is refused | PASS |
| `G5_g` | capture bytes are not a JPEG and nothing is stored | PASS |
| `G5_h` | no plant diagnosis can be obtained | PASS |
| `G5_i` | the missing capture-admission owner is recorded, and the record is **re-verified** against this tree | PASS |
| `G5_j` | a camera heartbeat reaches **durable F02** over the trusted path, naming the camera node | PASS |

`G5_j` is the load-bearing control: the frame travels over the camera's own device
certificate, through the real forwarding plugin, to a binding that names the camera,
and the durable `iot_event` names the **camera** and not the main node.

## 3. A recorded blocker, not a workaround

Measured facts about this tree:

- `iot/f01_contracts.py:581` — `capture_status` is an accepted **up** kind.
- `iot/f04_transport.py:84` — `INBOUND_DELIVERY_KINDS = ('telemetry', 'heartbeat', 'ack', 'result')`. **`capture_status` is excluded.**
- `iot/f03_contracts.py:80` — `INTENTS = ('pump_run', 'pump_stop', 'window_state')`. **No capture intent.**
- No F02 ingress path and no gateway capture boundary exist.

So a `capture_status` frame can be built, signed, published and validated against F01,
but there is **no accepted connected owner** to admit it into durable state.

Recorded as data in `CAPTURE_ADMISSION_BLOCKER` with
`disposition = BLOCKED_RECORDED_NOT_BYPASSED` and the precise minimal amendment:

> Add `capture_status` to `INBOUND_DELIVERY_KINDS` and add a capture request/status
> boundary owned by the connected layer (one durable capture id, expiry, one-time
> transition), then bind it to `Gateway` like `admit_receipt`. That is **G03 work, not
> CP03**.

`G5_i` re-verifies the blocker's stated cause against the tree at run time, so a
stale blocker record fails the control rather than ageing silently.

It was **not** worked around: widening `INBOUND_DELIVERY_KINDS`, adding an F02 table or
adding an F03 intent are all changes to protected production modules, and inventing a
parallel capture contract is explicitly forbidden.

## 4. Two harness constraints found by running

**(1) The broker ACL is per-device and not editable.** `scripts/f04_broker/broker_harness.py:192`
writes `topic write agrisense/up/{node}` from the world's own node assignment
(`device-one → n`, `device-two → n2`). A first attempt published a camera frame to
`agrisense/up/cam-1` from `device-two`; the broker **silently denied** it and the runtime
correctly reported `ingress_delivered = 0`. The camera therefore uses the second
identity's node (`n2`) — still a fully separate device with its own certificate,
credential, boot, session and sequences, which is the property G5 must show.

**(2) The F02 session must be the one the frame claims.** Opening `b1`/`s1` and
publishing a frame claiming `cb1`/`cs1` produced
`not_authorized / no single current session authority` — a correct refusal of a frame
naming a session the server never established. Fixed by opening the session with the
camera's own identifiers.

Both were found by instrumenting the actual refusal reason rather than guessing.

## 5. Mutation matrix — 5 mutants, 5 killed

| # | Mutation | Killed by |
|---|---|---|
| M-G5-1 | invented capture status accepted | `G5_e` |
| M-G5-2 | duplicate capture allowed | `G5_f` |
| M-G5-3 | mismatched capture id accepted | `G5_d` |
| M-G5-4 | plant diagnosis permitted | `G5_h` |
| M-G5-5 | session-preserving reconnect resets sequences | `G5_b` |

All five `imported_mutant=True`; all restores verified byte-identical
(`7d2fc2e7fc277bc4f54e39ba5515c1c21f57094abb4868729c6b949328833e91`).

## 6. Population and cleanup

```
G4 + G5 combined, broker environment:
tests/test_f04_continuous_runtime.py
tests/test_f04_main_node.py
tests/test_f04_lifecycle_corrections.py
tests/test_f04_pump_lifecycle.py
tests/test_f04_camera_node.py
                                    48 passed in 141.36 s
```

Default database **absent**; **0** surviving mosquitto processes.

One stale broker was found during development — a leak from earlier *failing* attempts
of `G5_j`, killed before the control was fixed. The clean re-run above confirms the
passing path leaves none. This is recorded because "0 brokers" is only meaningful if
the measurement is honest about what preceded it.

## 7. Non-claims

- **No real JPEG.** `synthetic_capture_bytes` returns a deterministic buffer with no
  SOI/EOI markers; `is_jpeg()` is asserted false.
- **No image storage.** `G5_g` asserts no file was written.
- **No disease inference.** `plant_diagnosis` refuses and says why. R5 disease
  inference remains downstream work.
- Authenticated JPEG upload and durable image receipt remain **G03** work.
- No new camera contract was invented, and no frozen F01 contract was widened.
