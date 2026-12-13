# D1 — recorded source allowlist and pre-edit diagnosis

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

**Entry** `9f271d9cfa7d9cfc0fb56e385a1eb4447a60847f` / tree `10cb76d9b7362e06e95dfcef36bff5415c99f870` / parent `b6630d7e5a063d3a7819bcfe96741aeda0a82d16`
Previous tested executable tree `6d46a875361180b85726608aa39b5ffb04ca3c92`. Recorded **before** editing per §7.

## Authorized paths

| Path | Purpose |
|---|---|
| `iot/f03_contracts.py` | D1 evidence identity + compatibility |
| `iot/f03_inbox.py` | validated extraction, persistence, conflict comparison |
| `iot/f03_connected.py` | validated extraction from `body.evidence` |
| `iot/f04_domain_reconciliation.py` | D1-B consumption, residual elapsed-time removal |
| `iot/f04_gateway.py`, `iot/f04_runtime.py` | D1-B consumption only |
| affected F03 receipt/connected tests; affected F04 recon/lifecycle tests; narrow D1 regressions | |

## Diagnosis 1 — the extraction defect is real and bounded

Verified by direct probe against a validated frame. `f03_connected` reads four fields
from `message.body`, where **none of them exist**; the actual validated values live on
`message.body.evidence`:

| Read today | Actual location | Today's fallback |
|---|---|---|
| `body.quality` | `body.evidence.quality` | `'ok'` |
| `body.reported_state` | `body.evidence.reported_state` | `None` |
| `body.provenance` | `body.evidence.provenance` | `'unknown'` |
| `body.synthetic` | `body.evidence.synthetic` | `None` |

Probe output: `evidence.quality='stale'` and `evidence.reported_quality='uncertain'` were
**discarded**, and a frame carrying `stale` quality would be durably recorded as `ok`.
That is exactly the "do not replace missing or unknown evidence with ok, qualified, real
or synthetic defaults" violation. **This is correctable within the authorized paths.**

## Diagnosis 2 — the measurement fields are not reachable on the receipt path

This is the part Central's proposal cannot fix inside F03, and it is recorded rather
than worked around.

`iot/f01_contracts.py` `_body_v3` maps the `result` kind for a **pump** resource to
**`PumpStateEvidence`** — `source`, `quality`, `reported_state`, `evidence_timestamp`,
`provenance`, `synthetic`. It has no `delivered_ml`, no `flow_ml_per_min`, no
`execution_duration_s`.

Probed: adding those keys to a `pump_run` evidence object is **rejected by F01**:

```
ContractRejected: pump state evidence: missing or unknown fields
```

The measurements exist only on `PumpResultEvidence`, which is reachable **only** through
the v3 `operation_evidence` kind (`OperationDeliveryEvidence`). That kind is:

* **not** in `iot/f04_transport.INBOUND_DELIVERY_KINDS = (telemetry, heartbeat, ack, result)`;
* **not** in `DELIVERY_KINDS`, so it cannot even become a `TransportDelivery`;
* **not** in F04's `_RECEIPT_KINDS`;
* has **no** F02 or F03 owner (F03 `INTENTS` is `('pump_run','pump_stop','window_state')`).

So for a validated `result` frame there is nothing to extract. Adding
`delivered_ml`/`flow_ml_per_min`/`execution_duration_s` plumbing to F03 today would be
**dead code with no source of truth** — the "unqualified evidence promotion" the packet
forbids. It is therefore **not implemented**, and the exact minimal amendment is returned
in `38_`.

This is the same structural boundary CP03 already recorded for the camera
(`CAPTURE_ADMISSION_BLOCKER` in `iot/f04_camera_node.py`): F01 accepts a kind that no
accepted connected owner admits. D1's measurement half is that blocker, for
`operation_evidence`.
