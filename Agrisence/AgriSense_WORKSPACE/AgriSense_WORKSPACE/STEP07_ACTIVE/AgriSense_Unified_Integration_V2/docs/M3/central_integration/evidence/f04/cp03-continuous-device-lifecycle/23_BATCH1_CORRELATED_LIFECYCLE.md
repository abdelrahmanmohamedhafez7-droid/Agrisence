# CP03 Batch 1 — the correlation seam, and one genuine single-dispatch lifecycle

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

**Entry HEAD** `6ed7f10d8f9ae0d3e816dc0f57394e1d11c3d981`
**Entry TREE** `6a3d8cb4e7f5d7b711ab262081d6c10cd16ce52d`

---

## 1. What was built

`iot/f04_domain_reconciliation.py` — one server-owned coordinator. It is passed to
`Gateway` at **trusted construction** and cannot be supplied per command, so there is no
per-command opt-out from mandatory correlation on the integrated path.

Ordering is the whole safety argument:

```
correlate  (no transition)  ->  transmit once  ->  classify  ->  reconcile on receipt
```

Correlation performs **no** domain transition (it reads the prepared intent and records
a durable link), so a transport refusal afterwards has nothing to unwind. The domain
*mutates* only in `reconcile_on_receipt`, driven by an admitted receipt.

### Rejected designs, recorded

* **Option B** (two outbox dispatches for one claim) — rejected: it breaks the accepted
  single-dispatch reservation.
* **Blind `domain_adapter.send()` then `transport_adapter.send()`** — rejected: it cannot
  distinguish "domain recorded" from "device executed".
* **An over-conservative reconciler** (`domain_advanced=False` always) — rejected on
  inspection: it reproduces exactly the C03_4 defect Central refused, a device result
  with zero domain operations. The seam must genuinely advance the domain or the
  checkpoint is not closed.

## 2. The three distinctions Central required, and where each is enforced

| Distinction | Enforcement |
|---|---|
| a domain transition is not proof the device executed | `dispatch_claimed` returns `domain_effect_is_not_device_execution=True`; correlation only *reads* the prepared intent |
| a transport refusal after a domain effect must not become a clean retry-eligible refusal | ordering: correlation precedes the wire and performs no transition, so a refusal has nothing to unwind; `verdict_class` separates `transport` from `domain` |
| a domain-side stop must not establish the device stopped | the reconciler stops the *domain* operation, and labels the axis `stopped_without_confirmation` / `result_completed_confirmed` — never "device stopped" |

## 3. Duration is measured, never chosen

An earlier draft backdated the start by a constant (`_MIN_RUN_S = 84.0`) to make the
service's `execution_duration_s` check pass. **That was fabricated elapsed time and was
removed.** Two instants genuinely exist:

* `f03_command_outbox.sent_at_utc` — written by the outbox **before** the transport;
* `observed_at` — the instant the **device** attests, on the admitted receipt.

Their difference is the only duration claimed. If it is not a real positive span, the
reconciler **refuses to confirm**, returns `no_measured_interval` /
`non_positive_interval`, and leaves the operation in its actual state, resumable. A
confirmed operation carrying an invented duration would be a fabricated physical fact —
worse than an unfinished reconciliation.

## 4. A false negative found and fixed during this batch

`_reconcile_receipt_effect` read the command identity from `applied` first. `applied` is
a **dict**, so `getattr(applied, 'command_id', None)` was `None` and the coordinator
reported `no_durable_command` for every receipt — leaving every reconciled operation
stranded while reporting a plausible-looking reason. Identity is now read from the
**admitted message body** (the value the receipt boundary already verified binds this
receipt to an issued wire), with the inbox record only as fallback.

## 5. Results

| Run | Result |
|---|---|
| `tests/test_f04_domain_reconciliation.py` (new, R1–R3) | **3 passed** in 67.07 s |
| focused regression: gateway + pump connected/lifecycle/correlated | **27 passed** in 105.26 s |
| CP03 closure subset (7 files) | **77 passed** in 235.16 s |
| full F04 population (30 files) | **323 passed, 3 failed** in 902.47 s |

Protection verified by `git diff --stat HEAD` (empty) on
`iot/f04_main_node.py`, `iot/f04_camera_node.py`, `iot/f03_domain.py`,
`iot/f03_outbox.py`, `iot/f03_ledger.py`, `iot/f03_prepare.py`, `iot/f04_runtime.py`,
`iot/f04_mqtt_adapter.py`, `services/pump_simulation.py`.

### The 3 failures are pre-existing, not caused by this batch

`test_f04_trust_consumption.py::test_A3_an_attestation_cannot_authorize_different_bytes`,
`::test_A3b_an_attestation_cannot_authorize_a_different_topic`,
`test_f04_trusted_publisher.py::test_T5_exact_bytes_source_topic_and_publisher_arrive_together`

Proven by stashing the Batch 1 changes and re-running exactly those three: they fail
identically with the working tree reverted (`3 failed in 5.37 s`). They are an
F01/mqtt-adapter structural-validation path, outside this batch's allowlist, and are
carried into Batch 4 rather than silently repaired here.

## 6. What Batch 1 does NOT establish

Windows are not yet exercised through the seam; the duplicate-counter projection,
malformed-message containment, and lost ACK/result/in-flight restart (C01/C04 residuals)
are untouched; A5/A6 discharges are untouched. Those are Batches 2–4.
