# 41 — CP03 CONNECTED OPERATION EVIDENCE: VERDICT

CHECKPOINT=F04_CP03_OPERATION_EVIDENCE_INTEGRATION
TESTED_HEAD=9ac8641548fa4e6702a66afccdb915861015ed92 (batch 2) + batch 3 working tree
PHASE_COMPLETED=false
CENTRAL_ENGINEERING_ACCEPTED=false

---

## 1. WHAT WAS BUILT

The EXISTING F01 v3 `operation_evidence` message is now admitted end to end. No new
protocol, no new operation intent, no alternate ledger, no schema migration, no F01 or
F02 change.

**Ingress** — three touch points, each necessary:

| module | change |
|---|---|
| `f04_transport.py` | `operation_evidence` added to `DELIVERY_KINDS` (the tuple that actually guards construction) and to `INBOUND_DELIVERY_KINDS` |
| `f04_runtime.py` | added to `_RECEIPT_KINDS` so it routes like `result` through the principal derivation and authority boundary, with no shortcut |
| `f04_gateway.py` | dispatches to the F03 owner; resolves the run from durable state before requesting a projection |

**Correlation** — `f03_connected.admit_connected_operation_evidence`, in this order:
(1) resolve THE durable pump run, refusing zero *and* ambiguity; (2) re-validate the
issued wire through F01, reconstructing the session wrapper from durable state because
`wire_payload` stores canonical *content*; (3) `correlate_operation_evidence_with_run` as
a **structural predicate only**; (4) the SAME `verify_receipt_against_authority` gate,
with an operation-evidence branch verifying operation and resource against the resolved
run; (5) version discipline; (6) durable admission as a version-3 identity.

**Identity** — `evidence_version` is now a three-step ladder (3 ⊃ 2 ⊃ 1). v1 and v2
digest preimages are byte-identical to before.

**Durable representation** — stored as `kind='result'` with
`payload['evidence_kind']='operation_evidence'`. The schema's
`CHECK(kind IN ('ack','result'))` is untouched.

**Conflict** — `_logical_observation_key = (command_id, evidence_kind, operation_id,
result_kind, observed_at_utc)`. A same-key, different-content report is
`CONFLICTING_LOGICAL_OBSERVATION`: the earlier row survives, nothing is overwritten.

---

## 2. OE01–OE12 MAPPING

| control | obligation | evidence |
|---|---|---|
| OE01 | valid operation_evidence travels the real path into the durable owner | **PASS** — simulator → loopback MQTT → trusted forwarding → F01 → transport → runtime → gateway → F03 |
| OE02 | original run resolved from server-owned records | **PASS** — caller supplies no command identity; ambiguity refused |
| OE03 | sufficient measurements confirm the domain | **PASS** — `domain_outcome='confirmed'`, duration 30.0 s |
| OE04 | delivery is the measurement, not the reservation | **PASS** — confirmed 145.5 ml vs a 150.0 ml reservation |
| OE05 | state-only result cannot confirm delivery | **PASS** — same run, state result admitted, no delivered volume |
| OE06 | wrong/foreign/regressed inputs refused | **PASS** — `no_correlated_run`, `resource_mismatch`, version refused |
| OE07 | exact replay creates no duplicate water effect | **PASS** — `duplicate`/`IDENTICAL_REPLAY`, one debit |
| OE08 | contradictory content for one observation detected | **PASS** — `CONFLICTING_LOGICAL_OBSERVATION`, original preserved |
| OE09 | later contradictory evidence cannot silently win | **PASS** — `already_terminal`, `domain_advanced=False`, volume unchanged |
| OE10 | restart resumes without retransmission or double debit | **PASS** — outbox byte-identical, one debit |
| OE11 | partial/missing execution stays unconfirmed | **PASS** — no duration ⇒ unconfirmed, zero debit |
| OE12 | legacy compatibility and window evidence intact | **PASS** — v1 id unchanged; window keeps position/quality |

`OE01`/`OE05`/`OE03` use actual simulator-generated frames published by a real MQTT
client on the device certificate. OE02/OE04/OE06–OE11 drive the same F03 admission
function with F01-validated wire frames and the REAL pump lifecycle
(acknowledge→start→stop), so the service's own consistency checks (duration vs recorded
span, delivered vs reservation tolerance) are genuinely exercised rather than bypassed.

---

## 3. MUTATION RESULTS

| mutation | result |
|---|---|
| M-OE1 remove `operation_evidence` from `INBOUND_DELIVERY_KINDS` | **SURVIVED** — see §4 |
| M-OE1b remove it from `DELIVERY_KINDS` (the enforced tuple) | **KILLED by OE01** |
| M-OE2 accept an arbitrary row instead of resolving the run | **KILLED by OE06** |
| M-OE3 content-digest-only conflict handling | **KILLED by OE08** |
| M-OE4 reservation substituted for delivery | **KILLED by OE04** |

All source restored and verified by SHA-256 after each.

### 4. A REAL FINDING FROM THE SURVIVING MUTATION

M-OE1 survived, and it is not a weak control -- it exposed a genuine property of the
codebase: **`INBOUND_DELIVERY_KINDS` is exported but never enforced as a predicate.**
`f04_runtime` imports it as `_INBOUND_KINDS` for documentation, but the tuple that
actually guards `TransportDelivery` and `OutboundFrame` construction is `DELIVERY_KINDS`.
Removing the kind from the descriptive tuple therefore changes no behaviour.

Recorded, **not fixed**: making `INBOUND_DELIVERY_KINDS` enforced would change the
inbound/inbound-vs-outbound contract for every kind, which is outside this packet's
bounded authorization. The mutation was re-run against the enforced tuple (M-OE1b) and
killed OE01. This is the honest disposition.

---

## 5. OTHER REAL DEFECTS FOUND AND CORRECTED DURING THE WORK

Each was caught by the accepted contracts or controls, not by preference:

1. **Logical-observation key omitted the evidence class.** A first-ever measurement at
   the same command and instant as an existing state-only result was reported as a
   contradiction, failing D03/D06/D11. A state result and a measurement are not competing
   accounts of one quantity. Fixed by adding `result_kind` to the key. **The controls were
   not weakened to accommodate the bug.**
2. **The gateway read `body.command_id` before dispatch.** An operation-evidence body has
   no `command_id` (frozen F01 shape), so the run is now resolved first, by an
   ambiguity-refusing lookup.
3. **`verify_receipt_against_authority` had no operation-evidence branch,** and its local
   `body` was only bound inside the ack/result branches.
4. **`wire_payload` stores canonical content, not the session wrapper.** Re-validation
   reconstructs the wrapper from durable state (issuance-snapshot session + stored content
   + that content's own canonical digest).
5. **Admission returned the `Applied` dataclass** where the gateway/runtime read a
   mapping. Fixed at the source, not by patching the reader.
6. **`_admitted_receipt` used newest-wins-then-fullest-wins,** which §6 forbids. Replaced
   with hysteresis: the first sufficient measurement is never displaced by a later report.

---

## 6. WHAT IS NOT CLAIMED

Qualified runtime acceptance, CP03 final acceptance, P4 handoff completion, physical
actuation, and any measurement authority. A measurement authorizes nothing: it cannot
issue a command, start a run, or retransmit the original.

---

## 7. ACTUAL REGRESSION RESULTS

| population | result |
|---|---|
| `tests/test_f03_*.py` | **223 passed, 2 skipped** |
| F04 half 1 — transport/authority/adapter/broker/principal/gateway/runtime | **187 passed**, 159.85 s |
| F04 half 2a — lifecycle/restart/causal/trust/A5-A6/routing | **128 passed**, 472.31 s |
| F04 half 2b — reconciliation/operation-evidence/pumps/windows | **67 passed**, 1362.09 s |
| **F04 consolidated** | **382 passed, 0 failed**, 0 errors, 0 skipped |

The population was executed in three scripted segments of ONE consolidated run because a
single invocation exceeds the 1800 s execution limit. Every segment is recorded as a JUnit
artifact beside this file; together they cover the whole population exactly once.

### 7.1 NODE CONSERVATION — 382, and why it is not 379

Baseline at `9f271d9` was 351. D1 added 16 nodes (D01–D15, D09 split in two) and this
packet added 12 (OE01–OE12), which predicts 379. The actual count is **382**, and the
delta is fully accounted for rather than waved through:

adding `operation_evidence` to `DELIVERY_KINDS` grew **three existing parametrized
sweeps by one node each** — `test_all_declared_kinds_are_accepted[kind]`,
`test_declared_dispatch_outcomes_are_accepted[kind]` and the inbound-partition sweep all
iterate the declared tuple. These are not new tests: they are the same controls
correctly covering one more declared kind. **The +3 is a consequence of the amendment
being declared, not of new assertions.**

No test function was deleted. `test_G4_d` was **updated, not removed**: it asserts the
ingest/receipt partition is exhaustive, and the partition gained a member. The amended
assertion is strictly stronger — it names the exact expected receipt set rather than a
bare subset check.

### 7.2 ONE FAILURE FOUND AND FIXED DURING THE POPULATION

`test_G4_d_the_runtime_routes_on_the_transports_delivery_kind` failed on first contact:
it asserted `_RECEIPT_KINDS == {'ack','result'}` and
`_INGEST_KINDS | _RECEIPT_KINDS == _INBOUND_KINDS`. Adding the kind to `_RECEIPT_KINDS`
satisfied the union but contradicted the literal set, so the control failed and was
right to. The partition is the invariant that matters (every inbound kind classified
exactly once, no kind in both halves), so it was preserved and the expected set extended
to include `operation_evidence`. Nothing was loosened: the union, the disjointness and
the absence of an invented `'receipt'` kind are all still asserted.
