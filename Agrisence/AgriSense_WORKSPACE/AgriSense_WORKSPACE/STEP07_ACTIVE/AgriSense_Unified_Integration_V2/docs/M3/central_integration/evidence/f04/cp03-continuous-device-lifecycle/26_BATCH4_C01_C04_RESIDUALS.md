# CP03 Batch 4 — C01/C04 residuals

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

**Entry HEAD** `d7208c29dad6dee88bffb02c45aa50191ef607d6`

---

## 1. §5.1 — runtime duplicate-counter projection

`outcome='accepted'` is the frozen gateway contract and is **unchanged**. It means "the
ingest boundary processed this delivery", not "this delivery was new": a QoS1 duplicate
arrives as `accepted` with `disposition='duplicate'`.

The runtime read only `outcome`, so a real redelivery was counted as a fresh admission
and `ingress_duplicate` could never move. Now:

* `_classify_ingest(outcome, disposition)` projects both facts;
* `count_ingest` records them **independently** — a duplicate that was accepted is both
  a duplicate and an admission. Counting them as mutually exclusive was the defect.

## 2. §5.2 — malformed-message containment

`MqttTransportRefused` is a `TransportRefused`: the adapter declined **one payload**
whose application kind cannot be established, and refuses to guess it. That propagated
out of `receive`, and the runtime raised `RuntimeFailed` — so **any publisher on the
shared uplink could halt a node by sending junk**.

The runtime now contains it: the refusal is counted (`ingress_refused`), recorded as
`malformed_message_contained`, **nothing is admitted**, and the loop continues. The
carrier being unavailable still fails the runtime, because that is a different fact and
must not be swallowed.

## 3. C04 — lost ACK

A lost ACK is a missing acknowledgement, not a missing execution. R12 proves the result
alone reaches `confirmed`, and that the reconciler *walked* the acknowledgement step
itself rather than inventing one.

## 4. Results

| Run | Result |
|---|---|
| `test_f04_domain_reconciliation.py` | **13 passed** (R1–R12, both lanes parametrized) |
| runtime/routing/recovery/restart/gateway/connected/pump | **81 passed** in 332.93 s |
| full F04 population (30 files) | **333 passed, 3 failed** in 1168.83 s |

### The 3 failures remain pre-existing and out of this allowlist

`test_f04_trust_consumption.py::test_A3_*`, `test_f04_trusted_publisher.py::test_T5`.

They fail **inside `MqttTransport.receive`** at `tests/test_f04_trust_consumption.py:352`
— before a runtime exists, so §5.2 containment is not on that path. They are the F01
structural-validation / mqtt-adapter trust path, which `22_PATH_ALLOWLIST_RECORDED.md`
places explicitly out of scope. They were reproduced identically with the Batch 1
changes stashed, and no attempt is made here to "fix" a protected boundary to make a
count look better.
