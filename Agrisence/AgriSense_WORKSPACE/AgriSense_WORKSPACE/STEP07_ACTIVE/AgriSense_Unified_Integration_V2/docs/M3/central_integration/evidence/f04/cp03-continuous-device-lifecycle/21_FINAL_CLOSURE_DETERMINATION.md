# CP03 — Final Functional Closure Determination

**Date:** 2026-12-11
**Environment:** supplementary runtime — **NOT canonical, NOT qualified** (P1 owns
qualification; GLVND 1.6.0 remains unresolved by P1's workstream, not this one)
**Determination:** **`F04_CP03_BLOCKED_WITH_ACTUAL_EVIDENCE`**

> `PHASE_COMPLETED=false`
> `CENTRAL_ENGINEERING_ACCEPTED=false`
> `FULL_RUNTIME_QUALIFICATION_PENDING=true`

Not `STATUS=F04_CP03_FUNCTIONAL_CLOSURE_CANDIDATE`, and the reason is stated precisely
in §3 rather than implied.

---

## 1. Verdicts

| Obligation | Verdict | Basis |
|---|---|---|
| **C01** real runtime routing | **CLOSED** | 7 controls; a hard-coded `'telemetry'` default replaced by F01-v3-derived classification; mutation kills 5/7 |
| **C02** correlated connected pump lifecycle | **PARTIAL** | 3 controls; the receipt-side chain is closed and correlated, the single-dispatch domain correlation needs a protected-interface decision |
| **C03** Window A | **CLOSED** | parametrized per lane; real MQTT command/ACK/result |
| **C03** Window B | **CLOSED** | same control, lane 'b'; lanes proved independent |
| **C04** real network recovery | **CLOSED** | 3 controls; real disconnect/reconnect, real broker restart on a new port, real duplicate |
| **C05** camera disposition | **SATISFIED, zero production change** | 10 controls; blocker recorded, not bypassed |
| **C06** A5/A6 | **PARTIAL DISCHARGE** | 10 controls; mechanical properties established, governance residuals named |

## 2. What was actually changed in production

Exactly **two** production corrections, both inside the authorised F04 modules:

```
iot/f04_mqtt_adapter.py    +72 −2    C01: _classify_forwarded() replaces the
                                      `deliver_on or 'telemetry'` default; kind is
                                      derived from the accepted F01 v3 validator.
iot/f04_runtime.py          +8 −2    C01: _receipt_source_id() accepts the verifier's
                                      `source_topic` provenance key as well as `topic`.
                                      No real broker-forwarded receipt could ever supply
                                      it before, so every real ACK/result refused.
```

Protected modules are **byte-identical** to their pristine records:

```
iot/f04_gateway.py       1a4d46e6…
iot/f04_main_node.py     84adfdad…
iot/f04_camera_node.py   7d2fc2e7…
```

No F01/F02/F03 contract, no scientific profile, no historical test, no domain owner was
modified. No second ledger, outbox, command ledger or classifier was created.

## 3. Why this is BLOCKED and not a FUNCTIONAL_CLOSURE_CANDIDATE

The packet defines the candidate status as functional closure with P1 adoption pending.
Functional closure is **not** claimed, for one reason that is a finding rather than a
shortfall:

**C02's single-dispatch correlation is impossible on the current accepted interfaces.**
`f03_outbox.dispatch(conn, claim, adapter, …)` takes **one** adapter.
`f03_domain.ConnectedIrrigationAdapter` drives the pump domain and never transmits;
`f04_gateway._OutboxTransportAdapter` transmits and never touches the domain; the F04
gateway has **zero** references to the pump domain. One dispatch therefore performs one
of the two effects, and a second dispatch is refused as non-claimable because the outbox
has already recorded `SENT`.

Closing it needs either a new `domain_adapter` keyword on `Gateway.dispatch_claimed` or
a composition decision that changes a protected F03/F04 boundary. The packet says to
**propose** that, not perform it. `15_C02_CORRELATION_FINDING.md` records both options
and why the smaller one (sequencing at the runtime) is wrong.

C06 is likewise PARTIAL: the unmatched-attestation quantifier is unreachable by any
finite test, and contradictory-record outcomes not constructed here remain unproven.
Those are named, not absorbed.

## 4. The full population, measured together

```
83 committed CP03 controls (unmodified)
+ 7  C01 runtime routing
+ 3  C02 correlated pump lifecycle
+ 6  C03 connected windows
+ 3  C04 network recovery
+10  C06 A5/A6 discharge
+ 5  preserved A5/A6 applicability controls
= 112 passed in 734.38 s, 0 skipped, 0 brokers, database ABSENT
```

Junit: `junit-2026-12-11-CP03_FINAL.xml`.

## 5. What is explicitly NOT claimed

- Not a qualified-runtime result. The runtime is supplementary; P1 owns qualification.
- No connected capture, JPEG upload/storage, or disease inference (C05).
- No physical actuation, and no calibrated volume from raw flow pulses.
- No `api.app` change and no frozen-contract widening.
- Not acceptance. `CENTRAL_ENGINEERING_ACCEPTED=false`.

## 6. Exact next operations, in order

1. **Decide C02.** Accept, reject or modify the `domain_adapter` proposal in
   `15_C02_CORRELATION_FINDING.md`. This is a protected-interface decision and is
   Central's, not this workstream's.
2. **P1 adoption.** Apply the canonical runtime and re-run the 112-case population on
   it. Until then nothing here may be reported as a qualified-runtime result.
3. **A6 residual.** If contradictory-record reconciliation is to be claimed, it needs a
   constructed population under adversarial disagreement. That is new work.
4. C04's `lost ACK/lost result` loss-injection control, if a dedicated control is
   wanted: what exists today is the boundary's refusal to treat an absent receipt as
   success, which is a weaker (and honestly narrower) claim.

Do not start CP04, F05 or G01–G06 from this checkpoint.
