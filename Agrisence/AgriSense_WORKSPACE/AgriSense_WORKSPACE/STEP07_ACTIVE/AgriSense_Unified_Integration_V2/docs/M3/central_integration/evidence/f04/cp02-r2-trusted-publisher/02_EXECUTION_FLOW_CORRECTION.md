# CP02-R2 — Execution-Flow Correction and A5/A6 Final Disposition

**Central's correction is right and is accepted without qualification.** CP02-R1 wrote:

> "[CP02] never enters that path … the only path that submits work into F02's worker is
> `executor.submit_ingest(...)` … `tests/test_f04_broker_integration.py` and
> `tests/test_f04_mqtt_*.py` never call `submit_ingest`."

That statement was **false for the checkpoint it described**, because CP02-R1 also shipped
`test_f04_broker_to_f02_chain.py::test_K1_*`, which calls `Gateway.ingest` against a real
`SimulationExecutor`, and `Gateway.ingest` submits into F02. The two sentences cannot both be
true, and the K control is the one that is accurate: it ran and admitted a delivery.

---

## 1. The four things that were being conflated

These are separate mechanisms at separate boundaries. CP02-R1 merged them into one claim, which
is how a true statement about one became a false statement about another.

| # | Mechanism | Boundary | Entry point | Does CP02 use it? |
|---|---|---|---|---|
| 1 | **Receipt authority** | inbound ACK/result from a command | `Gateway.admit_receipt` → `ConnectedAuthorityCoordinator` | **yes** |
| 2 | **Telemetry / heartbeat ingress** | device observation → F02 | `Gateway.ingest` → `executor.submit_ingest` | **yes** (K control) |
| 3 | **Worker entry** | the F02-B23 worker's own ownership gate | F02-B23 `ManagedSimulation` ownership | **no** — never touched |
| 4 | **Connection reconciliation** | transport attestation vs F02 enrollment vs ledger | `BrokerVerifier` + `derive_f02_principal` | **yes** (new in R2) |

## 2. Verified from source, not asserted

| Claim | Source location | Verified |
|---|---|---|
| `Gateway.ingest` submits into the executor | `iot/f04_gateway.py:359` — `handle = self._executor.submit_ingest(...)` | yes |
| The K control reaches it | `tests/test_f04_broker_to_f02_chain.py` — `gw.ingest(delivery)`, outcome asserted `== 'accepted'` | yes |
| The F02 worker ownership gate is a different thing | `iot/f02_b23_executor.py` `_run()` → `ManagedSimulation(..., require_b23=True)` and `validate_boundary(...)` | yes |
| CP02 does not alter that gate | no CP02 commit touches `iot/f02_*`; blobs `0e5c803f` (executor) and `2b903ade` (validation) MATCH | yes |
| Receipt authority is a separate path | `Gateway.admit_receipt`, `ConnectedAuthorityCoordinator.admit_under_lease` | yes |

So the correct statement is:

> CP02 **does** enter F02 ingress (`submit_ingest`) through `Gateway.ingest`, and it **does**
> perform connection reconciliation. CP02 **does not** enter, exercise or qualify the F02-B23
> **worker entry ownership gate**, which is what `ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE`
> and the `B23_SPECIFIC_NEGATIVE_CAUSE` residual are about.

## 3. Does CP02 consume the historical A6 reconciliation mechanism?

**No, and this is now demonstrated from execution flow rather than asserted by count.**

The historical `A6_INT_01` residual is the question: *what is the negative cause of the B23
worker entry refusal?* Two facts stand recorded — `ACTUAL_WORKER_ENTRY_REFUSAL=OWNERSHIP_GATE`
and `B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED_BY_THAT_PROBE`.

CP02's reconciliation is `ReconciliationRequired(ReconciliationCharge(...))` raised at the
**authority/bridge** boundary with distinct subjects:

```
f02_authority_unavailable          no F02 executor attached
no_durable_command                 command_id with no durable ledger record
authority_moved_inside_lease       authority changed between read and consumption
persisted_issue_wire_digest_mismatch / _unreadable
{field}_missing_from_projection
```

That is a **refusal-and-report** mechanism at F04's admission boundary. The A6 residual is a
**negative-cause question about a different component's ownership gate**. They are not the same
mechanism, they run at different boundaries, and CP02 does not consume the latter — it cannot,
because it never reaches it. `ManagedSimulation`'s ownership refusal is F02's own code and is
unchanged (blob `0e5c803f`/`2b903ade`).

The distinguishing test: if CP02 *did* consume the A6 mechanism, a mutation of F02's ownership
gate would change a CP02 outcome. It cannot, because F02's executor and validation modules are
byte-identical to the authorized entry and no CP02 control depends on their internal refusal
behaviour.

## 4. Final A5/A6 disposition

| Predicate | Disposition | Blocks exactly this |
|---|---|---|
| `A5_R1_Q02` reuse question ("is the adopted source the one that ran?") | **NOT_APPLICABLE_WITH_SOURCE_AND_EXECUTION_EVIDENCE** | nothing in CP02. CP02 reuses nothing from that wrapper; all 13 protected pins MATCH. |
| `A5_R1_Q02` lane Central acceptance | **OPEN_BLOCKING_APPLICABLE_REUSE** (governance act, not evidence) | the lane's own closure paperwork only |
| `A6_INT_01` strict reconciliation, as a **precondition for reuse** | **OPEN_BLOCKING_APPLICABLE_REUSE** | reuse of F04's reconciliation as established applicable reuse downstream. The residual is a negative-cause question about the B23 worker entry, which CP02 does not qualify. |
| Connection-attestation reconciliation **as CP02 implements it** | **VERIFIED_WITH_CAUSAL_EVIDENCE** | — proven by T1–T6 and the `M-R2-1`/`M-R2-3` mutants, which show the broker-origin binding is load-bearing |
| Real broker→F02 admission | **VERIFIED_WITH_CAUSAL_EVIDENCE** | — K control plus T1–T6 |

**Downstream obligations retained unchanged:** `RT02`, A2, A4.

### 4.1 What each open item blocks operationally

- `A6_INT_01` blocks: representing F04's reconciliation as **accepted downstream reuse**. It
  does **not** block CP02's own correctness, and it does not block this publication: CP02
  establishes its own predicate by its own evidence rather than by borrowing A6's.
- `A5_R1_Q02` lane acceptance blocks: nothing in CP02. It is a governance act on a lane CP02
  does not consume.

## 5. Non-claims

- No historical A6 closure is claimed, and the CP02-R1 wording that implied CP02 stayed outside
  `submit_ingest` is withdrawn as incorrect.
- No parent/child **connection**-population conservation is claimed. T1–T6 reconcile individual
  deliveries; they do not enumerate a connection population.
- No claim that a passing positive proves every malformed attestation is rejected.
- No claim that a broker PUBACK is acknowledgement or domain completion.
