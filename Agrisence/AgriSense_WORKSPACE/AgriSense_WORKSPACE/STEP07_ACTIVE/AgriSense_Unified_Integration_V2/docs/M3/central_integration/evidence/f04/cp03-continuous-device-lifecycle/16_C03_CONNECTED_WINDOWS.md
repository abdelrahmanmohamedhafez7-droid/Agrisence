# C03 — Both Connected Windows Over the Real Broker

**Date:** 2026-12-11
**Environment:** supplementary runtime (NOT canonical, NOT qualified)
**Determination:** `C03_CLOSED` on the supplementary runtime
`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

---

## 1. What the eight accepted controls already proved, and what they did not

`tests/test_f04_dual_window.py` (8 controls, all still passing) establishes the *domain*
properties of lanes A and B: separate resource keys, independence of transitions,
synthetic position evidence with no limit switch, a genuinely cooler night band so
nighttime cooling is legitimate, window-scoped operations, dwell, and no silent window
defaulting.

None of them puts a window command on a wire. C03 adds the connected path and keeps
every one of those eight controls green (see §4).

## 2. New controls — `tests/test_f04_window_connected.py`, 6 controls

| Control | What it establishes |
|---|---|
| C03_1 (×2, lanes a and b) | issue → issued-wire binding → real down-topic delivery → device ACK on its own certificate → broker → plugin → transport → **ordinary runtime** → receipt boundary → durable ACK. Parametrized per lane so a control that only ever worked for one lane cannot pass. Asserts each command's `resource_key` differs from the other lane's. |
| C03_2 | **one lane fails, the other succeeds.** A lane-B frame carrying lane-A's digest is recorded against *neither* lane, and lane A's own healthy ACK immediately afterwards is admitted. Proves a per-frame refusal is per-frame — not a dead ingress worker that would make a healthy lane collateral damage. |
| C03_3 | a redelivered window ACK is a **replay, not a second acknowledgement**: delivered twice over two real broker connections, `receipt_count == 1`. |
| C03_4 | a window **result** reaches the receipt boundary with honest position: `provenance='synthetic_fixture'`, and the vent domain has created **zero** operations — recording evidence is not performing a transition. |
| C03_5 | an expired window command is refused **before any send** (`outcome='refused'`), and leaves no domain correlation row. |

Nothing in C03 changes a scientific threshold. Profiles are read, never written. The
night band remains cooler than the day band and G7_d still pins that nighttime cooling is
legitimate; no blanket nighttime prohibition was introduced.

## 3. Two frozen-contract details my first attempt got wrong

Recorded because they are the kind of error this packet exists to catch, and because the
C01 classifier caught both rather than letting them through:

1. `result_kind` for a window resource is **`window_set_state`**. `window_state` is the
   *intent* name. The first frame used the intent name and was refused with
   `result_kind: unsupported value`.
2. A window result uses the **v2 evidence shape** (`reported_state`,
   `reported_quality`, `provenance`), not the pump state-evidence shape. The pump's
   `synthetic` key does not apply here; `provenance='synthetic_fixture'` is the honest
   marker.

Both were fixed by reading the frozen validator and the accepted F03 connected suite
(`test_f03_cp03_connected.py:1279`), not by relaxing anything.

A third correction: an expired command reaches the outbox as **`refused`**, not
`failed`. `refused` is the outbox's vocabulary for "a gate stopped this before any
transmission" — the stronger statement, and the one that is now asserted.

## 4. Regression

```
tests/test_f04_dual_window.py (8 accepted controls) + test_f04_window_connected.py (6)
14 passed in 190.60 s, 0 brokers, database ABSENT
```

The eight accepted dual-window controls are unmodified and still pass.

## 5. Status

C03 closed on the supplementary runtime. The connected command/ACK/result path exists
for both lanes, lane independence is demonstrated at the transport boundary, duplicate
delivery is idempotent, expiry refuses before send, and position evidence is honest.

`STATUS=F04_CP03_BLOCKED_WITH_ACTUAL_EVIDENCE` (C02 remains PARTIAL; C04–C06 open).
