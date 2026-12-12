# C05 — Bounded Camera-Stub Disposition

**Date:** 2026-12-11
**Environment:** supplementary runtime (NOT canonical, NOT qualified)
**Determination:** `C05_SATISFIED_NO_PRODUCTION_CHANGE`
`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

---

## 1. What C05 asked for, and what was done

The packet's C05 requirement is a **disposition**, not new capability:

* preserve the camera node and its heartbeat;
* keep the `capture_status` G03 dependency;
* no new intent, no ledger widening, no frozen-contract widening;
* no full connected-capture claim.

All four are already true of the tree and are now re-verified rather than assumed. **No
production file was changed for C05.** That is the correct outcome: the obligation was to
bound the claim, not to build a camera pipeline.

## 2. Verification, checked against the tree rather than asserted

```
tests/test_f04_camera_node.py        10 passed in 18.54 s
iot/f04_camera_node.py sha256        7d2fc2e7…   (pristine, unmodified)
F03 INTENTS containing 'capture'     NONE
'capture_status' in INBOUND_DELIVERY_KINDS   False
```

The ten accepted controls cover exactly the required ground:

| Control | What it bounds |
|---|---|
| G5_a | the camera has its own identity and does not share the main node's |
| G5_b | reconnect continues the sequence; a boot replacement resets it |
| G5_c | the camera heartbeat validates against frozen F01 |
| G5_d | `capture_status` answers the request it corresponds to — and an answer to a different capture is REFUSED (the correlation claim) |
| G5_e | the camera cannot widen the frozen `capture_status` vocabulary (`capturing`/`captured`/`failed`/`unknown` only) |
| G5_f | a duplicate capture id is refused |
| G5_g | the capture bytes are not a JPEG and are not stored |
| G5_h | no plant diagnosis can be obtained |
| G5_i | the missing capture-admission owner is **recorded, not bypassed** |
| G5_j | a camera heartbeat reaches durable F02 over the trusted broker path |

## 3. The `capture_status` G03 dependency, stated precisely

`capture_status` is a frozen F01 camera round-trip kind, not an inbound delivery kind.
`test_G5_i` asserts both halves *live*: that `capture_status` is absent from
`INBOUND_DELIVERY_KINDS`, and that no F03 intent contains `capture`. If either changed,
the recorded blocker would become stale and the control would fail — so the record cannot
silently rot into a false claim.

The blocker is `BLOCKED_RECORDED_NOT_BYPASSED` with a minimal proposed amendment. C05
does **not** perform that amendment: it would widen a protected interface, which the
packet requires to be proposed rather than unilaterally made.

## 4. What is explicitly not claimed

* No connected capture support. Capture is request/status-shaped and has no durable
  admission owner.
* No real JPEG upload, no image storage (`G5_g` asserts the bytes are neither).
* No disease inference (`G5_h`).
* No physical camera actuation.

## 5. Status

C05 satisfied with zero production change. `STATUS=F04_CP03_BLOCKED_WITH_ACTUAL_EVIDENCE`
(C02 PARTIAL; C06 open).
