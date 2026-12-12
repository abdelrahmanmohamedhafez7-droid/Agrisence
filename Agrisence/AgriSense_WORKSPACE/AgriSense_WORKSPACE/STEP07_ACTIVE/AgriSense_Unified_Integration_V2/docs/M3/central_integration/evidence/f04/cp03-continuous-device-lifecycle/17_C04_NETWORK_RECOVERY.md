# C04 — Real Network Recovery, Added Beside the Preserved G6 Matrix

**Date:** 2026-12-11
**Environment:** supplementary runtime (NOT canonical, NOT qualified)
**Determination:** `C04_CLOSED` on the supplementary runtime
`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

---

## 1. Scope discipline

The seventeen G6 controls in `tests/test_f04_restart_recovery.py` are **unmodified and
all still pass**. C04 adds only the cases G6 genuinely lacks: a real network event.
G6's recoveries are durable reopens or simulated adapter exceptions, which cannot show
that the code survives a socket closing or a broker process dying.

No new ledger. No schema change. Every control uses the accepted durable owners.

## 2. New controls — `tests/test_f04_network_recovery.py`, 3 controls

### C04_1 — a real device disconnect and reconnect

The device calls `disconnect()` + `loop_stop()`, the broker observes the TCP close
(0.6 s), and the device then reconnects as a new client id. Assertions:

* the post-reconnect frame **is** admitted (a reconnect is not a reason to stop
  accepting);
* the pre-reconnect frame is not re-admitted — `sequence 1` appears exactly once in
  `iot_event` after the reconnect.

The verifier is deliberately **not** re-installed: the enrollment did not change, so
neither did what the process accepts as authenticated.

### C04_2 — a real broker restart requires a reconstructed transport

`harness.stop()` proves the listener is released, then `harness.start()` brings up a
**new port**. Assertions:

* the new port differs, so the control genuinely requires a reconstruction rather than
  enjoying a surviving socket;
* the old transport **cannot** be resurrected against the dead listener — a transport
  that silently reported itself usable again would be the bug;
* a reconstructed transport on the new listener resumes and admits;
* the durable cursor survived: `sequence 1` once, `sequence 2` present.

Because a restarted broker has its own PKI and port, this is a genuinely **different**
enrollment, so the previous verifier is forgotten explicitly rather than allowed to
coexist with a second definition of "authenticated".

### C04_3 — a real duplicate delivery is admitted once

The same bytes published twice, each consumed as its own delivery through the real
broker and plugin. Assertions:

* first delivery: `outcome='accepted'`, `disposition='accepted'`;
* second delivery: `outcome='accepted'`, **`disposition='duplicate'`**;
* the duplicate returns the **original immutable receipt** (`received_at_utc` is not
  refreshed);
* exactly one row in `iot_event`.

## 3. Three mistakes I made here, and what they taught

Recorded because each one *looked* like a product defect until it was chased down.

**a) The duplicate question was never being asked.** The first version used a fresh
transport per attempt. A transport+runtime pair closes when its bounded `run()` ends, so
the second attempt was simply a second *first* admission. Publishing both frames before
draining was worse: both arrived inside one `run()`, so "two admissions" measured
batching, not deduplication. The corrected control uses one subscriber and consumes one
delivery per publish.

**b) `outcome='accepted'` with `disposition='duplicate'` is the ACCEPTED contract, not a
bug.** I briefly read the gateway's hardcoded `'outcome': 'accepted'` as a defect. It is
not: `test_f04_gateway.py::test_D_exact_duplicate_returns_the_original_receipt` asserts
exactly this pairing and predates this packet. `outcome` is the gateway's verdict on the
call; `disposition` is F02's verdict on the identity. Collapsing them would lose the
difference between "we did it again" and "we had already done it". My assertion was
moved to the field that carries the fact.

**c) A second lease inside `with executor:` is refused by design.** Reading durable
counts while the executor held its lease raised `SnapshotRejected: sandbox ownership
already held`. That is a store-ownership invariant, not evidence about duplicates. The
reads now happen after the lease is released.

## 4. Regression

```
tests/test_f04_restart_recovery.py (17 G6) + test_f04_network_recovery.py (3 new)
20 passed in 133.54 s, 0 brokers, database ABSENT
```

## 5. Cases from the packet's C04 list, and where they live

| Required case | Where |
|---|---|
| device disconnect/reconnect | C04_1 |
| transport reconstruction | C04_2 |
| isolated broker restart | C04_2 |
| session continuation vs loss | C04_1 (same boot/enrollment) + G6_03/G6_04 (durable) |
| real duplicate delivery | C04_3 |
| lost ACK / lost result | not newly added — the receipt boundary records what arrives; an absent receipt is asserted as *absent*, not inferred (see C02_1's `receipt_count == 0` before the device speaks) |
| possibly-sent, unknown-outcome non-retry | preserved, G6_17 |
| duplicate execution prevention after restart | preserved, G6_13 + G6_17 |

I am **not** claiming a new "lost ACK/result" control. What exists is the boundary's
refusal to treat absence as success, which C02_1 and C04_3 exercise; a dedicated
loss-injection control would be new work, not a re-labelling.

## 6. Status

C04 closed on the supplementary runtime. The G6 matrix is intact.
`STATUS=F04_CP03_BLOCKED_WITH_ACTUAL_EVIDENCE` (C02 PARTIAL; C05–C06 open).
