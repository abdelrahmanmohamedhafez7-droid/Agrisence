# C02 — Correlated Connected Pump Lifecycle, and the Correlation Seam Finding

**Date:** 2026-12-11
**Environment:** supplementary runtime (NOT canonical, NOT qualified)
**Determination:** `C02_PARTIAL` — the receipt-side lifecycle is closed; the
single-dispatch domain correlation is **blocked on a protected interface** and is
proposed below rather than performed.
`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

---

## 1. What is now proved end to end, on one identity

`tests/test_f04_pump_correlated_lifecycle.py`, control `C02_1` runs a single command
through every stage and asserts the *same* `command_id`/`resource_key` survives each:

1. domain authority (`prepare_pump_request`) → 2. durable F03 command →
3. issued-wire digest (`issued_wire_digest`), asserted **different** from the local
command digest → 4. outbox claim → 5. real transmission, asserted against the
transport's own PUBACK'd record → 6. `SENT` state, asserted **not** to be evidence of
execution → 7. device ACK published on the device certificate → 8. authenticated
delivery through `MqttTransport` → 9. normal-runtime receipt admission
(`receipts_admitted >= 1`) → 10. result admitted the same way
(`receipts_recorded >= 1`) → 11. durable ACK + result for that command
(`f03_inbox.has_ack`, `latest_result_verdict`, `receipt_count == 2`).

Stage 11 is where the boundary is drawn honestly:

> `apply_result` **records; it does not confirm.** The control asserts the pump domain's
> water ledger is still untouched (`delivered_today_ml == 0`) after a device result.
> "The device reported a state" and "the domain reconciled an operation" are statements
> made by different owners, and collapsing them is exactly the manufactured success the
> packet forbids.

`C02_2` proves the correlation is the *protection*, not the receipt's plausibility: an
ACK naming command B while carrying command A's digest is recorded against **neither**
(`receipt_count == 0` on both ledgers). It uses two independent ledgers, because
preparing two commands for one resource is refused by the domain's own single-active-
operation rule — a real invariant, not a test obstacle.

## 2. The finding: one dispatch cannot perform both accepted effects

`C02_3` was written expecting to close the loop: dispatch a pump command over F04 and
find the durable domain correlation. It does not exist on that path, and the reason is
structural rather than a bug:

| accepted piece | what it does | what it does not do |
|---|---|---|
| `f03_outbox.dispatch(conn, claim, adapter, …)` | calls **one** adapter's `send` | take a list of effects |
| `f03_domain.ConnectedIrrigationAdapter` | drives the pump domain, writes `f03_domain_link` | transmit anything |
| `f04_gateway._OutboxTransportAdapter` | transmits the persisted issued wire | touch the pump domain |
| `Gateway.dispatch_claimed` | builds the transmitting adapter only | compose a second effect |

`iot/f04_gateway.py` contains **zero** references to the pump domain. So on the current
interfaces, a single F04 dispatch performs the *wire* effect; the *domain* effect
requires a second dispatch, and the outbox (correctly) reports the attempt as `SENT`
and non-claimable afterwards. Running both would either double-execute or require an
adapter that is partially one thing and partially the other.

The domain correlation itself is real and is proved — `C02_3` drives it through the
accepted `ConnectedIrrigationAdapter` and asserts the durable link, its `resolved` flag,
its `resource_key` equality with the command, and the domain record's own
`operation_id`/`resource_key`. What is not proved, and is **not claimed**, is that this
happens inside one F04 dispatch.

## 3. Proposed minimal interface change (NOT performed)

The packet says a protected-interface change is to be *proposed*, not made unilaterally.
The smallest change I can see that closes the gap without a second ledger:

**Option A — one adapter, two effects (preferred).** Add an optional
`domain_adapter` keyword to `Gateway.dispatch_claimed`. When present, the gateway builds
a composite adapter that calls `domain_adapter.send(...)` **first**, inside the outbox's
existing reservation, and only then transmits the persisted issued wire. Rationale:

* the outbox already establishes ownership, attempt state, expiry, disposition,
  issued-wire binding and current authority before *any* adapter runs, so the domain
  effect inherits all of it;
* ordering domain-before-wire means a domain refusal prevents transmission (safe: no
  physical effect), while a transmission failure after a successful domain effect is
  precisely the "possibly sent" case the outbox already models as `DispatchInterrupted`;
* no new table, no second ledger, no schema change — `f03_domain_link` already records
  the correlation.

**Option B — sequence at the runtime.** `ContinuousRuntime._drain` could drive a domain
dispatch and then a wire dispatch for the same command. This is smaller but wrong in one
specific way: the outbox marks the attempt `SENT` after the first dispatch, so the second
would be refused as non-claimable — the same dead end, moved.

I am not implementing either. Both change a protected F04/F03 boundary, and Option A also
needs a decision about who owns ordering semantics.

## 4. Regression

```
tests/test_f04_pump_correlated_lifecycle.py        3 passed  (93.78 s)
pump connected + pump lifecycle + C01 + C02       20 passed (271.51 s)
0 brokers
```

No production file was modified for C02. `iot/f04_gateway.py` and all F01/F02/F03
modules are untouched.

## 5. Status

`C02_1`, `C02_2` closed. `C02_3` closes the *correlation* but not the *single-dispatch*
claim, which is recorded as an open obligation with a concrete proposal. Overall
`STATUS=F04_CP03_BLOCKED_WITH_ACTUAL_EVIDENCE`.
