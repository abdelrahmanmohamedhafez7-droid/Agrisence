# C06 — A5 and A6: Discharges, Not Applicability Dispositions

**Date:** 2026-12-11
**Environment:** supplementary runtime (NOT canonical, NOT qualified)
**Determination:** `C06_PARTIAL_DISCHARGE` — mechanical properties established; both
governance-level residuals remain open and are named.
`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

---

## 1. Why this module exists

CP02 and G8 classified `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE`
and `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` as **APPLICABLE but not satisfied**.
Both records were honest and neither was a discharge: they said "this applies to F04"
without establishing that the property holds.

`tests/test_f04_a5_a6_discharge.py` establishes what can be established mechanically,
and states the boundary of each claim in the same control that makes it.

The five accepted applicability controls in `test_f04_reuse_predicates.py` are
**unmodified and still pass**.

## 2. A5 — the reusable wrapper must fail closed (4 controls)

| Control | Sub-property | How it is established |
|---|---|---|
| A5_1 | fail-closed wrapper | A dispatch with **no admitted ledger** refuses, and the refusal names the ledger. An instrumented executor and transport record **zero** entries — the refusal precedes any effect. |
| A5_2 | **pre-isolation** refusal | A claim carrying a **foreign owner token** is refused before the adapter is reachable. Again proved by absence of side effects, not by a return value. |
| A5_3 | process containment + failure propagation | Read from the executor's own implementation: it is thread-contained and refuses to stop itself from its own thread. Containment is a property of the code, so it is read from the code rather than inferred from a passing call. |
| A5_4 | evidence accounting / boundary | The A5 lane acceptance (`A5_R1_Q02`) is a **governance act** over the whole reusable surface. This module proves the mechanical properties; it does not perform the governance act. A5_4 asserts the applicability record still states A5 is open, so this module cannot silently start claiming more than the record supports. |

## 3. A6 — strict connection reconciliation (5 controls)

### 3.1 The two traps the packet names, refused explicitly

**"pytest node counts are not connection conservation."** `test_A6_5` asserts this *about
this very module*: it has a known number of `test_A6*` nodes, and only one of them opens
real broker connections. The two numbers are independent, so neither is conservation.
Connection accounting is read from the **broker's own log**, the only observer present
for every connection.

**"the B23 negative-cause probe is not strict reconciliation."** A probe showing a
known-bad input is rejected for a known reason says nothing about whether populations
reconcile. It is not counted here as A6 evidence.

### 3.2 Controls

| Control | Sub-property | How it is established |
|---|---|---|
| A6_1 | **authoritative connection-open accounting** | Three real connections are opened (two gateways, one device). Each is attributed to a **broker-verified username** read from `BrokerJournal` — the broker's own connection records — not from anything the test knows. |
| A6_2 | **attestation completeness** | A network-authenticated claim carrying **no attestation id** is refused, and the refusal names the attestation. Completeness means "every admitted delivery carries one", not the unreachable universal. |
| A6_3 | **invalid-record refusal** | A **fabricated** attestation id that was never issued is refused. "Issued" and "issued for these bytes" are different, so a stray id cannot stand as its own proof. |
| A6_4 | **parent/child population conservation** | Children (connections this control named) are reconciled against parent records the broker kept for them. An unseen connection is asserted against directly: `unseen == []`, and the population is then conserved as a **count**, not merely per item. |
| A6_5 | the node-count trap, made explicit | See above. |

## 4. What is still NOT claimed (the boundary)

- **Unmatched-attestation quantifier.** No finite test reaches "every possible unmatched
  attestation is rejected". What is claimed is that the specific classes constructed
  here are refused, and that each refusal names the attestation.
- **Contradictory records.** Where broker attestation, F02 enrollment and the ledger
  disagree in ways not constructed here, the reconciliation outcome remains unproven.
- **A5 lane Central acceptance.** A governance act, not claimed by C06.
- **Clean-host broker reproducibility.** The broker is a locally built Mosquitto 2.0.23
  invoked through `F04_MOSQUITTO`. Reproducible in *this* environment; not a
  portability claim.
- **Parent/child conservation scope.** This is about MQTT connections the broker
  observed in ONE harness run. It is **not** a claim about F02 session populations over
  time, which needs the F02-C worker qualification and is a different object.

## 5. Regression — the whole CP03 population together

```
83 committed CP03 controls (unchanged)
+ 7 C01 routing controls
+ 3 C02 correlated-pump controls
+ 6 C03 connected-window controls
+ 3 C04 network-recovery controls
+ 10 C06 A5/A6 discharge controls
+ 5 preserved A5/A6 applicability controls
= 112 passed in 734.38 s, 0 skipped, 0 brokers, database ABSENT
```

## 6. Status

`C06_PARTIAL_DISCHARGE`. The mechanical A5/A6 properties that a delivery boundary can
establish are established and are causally tied to controls. The residual claims are
named above and are not absorbed.

Overall `STATUS=F04_CP03_BLOCKED_WITH_ACTUAL_EVIDENCE`: C01, C03, C04, C05 closed; C02
PARTIAL (correlation seam needs a protected-interface decision); C06 PARTIAL (residual
claims named).
