# G06 CP01/CP02 R1 — two boundary corrections (correction record)

**Directive:** GC-G06-S01, checkpoint R1 (corrections confined to CP01/CP02 scope).
**Document class:** additive candidate evidence. No acceptance flag moves.
**Flags carried unchanged:** `GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`,
`PHYSICAL_ENABLEMENT=FALSE`, `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED`, `G04_ACCEPTED=FALSE`.

Two defects that Central reproduced are corrected **where they actually failed**. Nothing was made green by
relaxing a qualifier, by widening a window, or by introducing a second authorization system. The
surrounding CP01/CP02 artifacts are preserved unedited; everything here is additive to them.

---

## 1. Maintenance capability authenticity

**Finding (reproduced).** `require_operational` accepted a `MaintenanceGrant` that a caller had constructed
directly. A capability a caller can build is not a capability: the object carried the right *shape*
(`operation`, `target`, `reason`) and no evidence that anyone had *issued* it.

**Correction.** Issuance is now an identity, not a shape, inside the same module
(`services/g01/operational_authority.py`). No parallel gate, no new permission family, no second ledger.

| Element | Mechanism |
| --- | --- |
| Issued identity | `MaintenanceGrant` is only constructed by `offline_maintenance(...)`; the constructor is reached with a module-private issuer sentinel, so a caller-built instance is `_issued = False` and refuses with `MAINTENANCE_GRANT_UNISSUED`. |
| Durable issuance context | Issuance writes an `issued` row (grant id, per-instance secret nonce, operation, target, reason, deployment, expiry) to `data/offline_maintenance_audit.jsonl`. Consumption requires that row *and* that nonce: a copied instance in a fresh process cannot claim an issuance it never received. |
| Isolation re-checked at consumption | `AGRISENCE_OFFLINE_MAINTENANCE=1` is required and a production deployment (`AGRISENCE_DEPLOYMENT` ∈ production set) is refused — at issuance **and** again when the grant is spent, so a grant cannot outlive the environment it was issued in. |
| Currency | `GRANT_TTL_S = 900`; expiry is checked before binding. |
| Operation/target binding | The issued `(operation, target)` pair is compared with the requested pair: `MAINTENANCE_GRANT_MISMATCH`. |
| Atomic single use | Consumption re-reads the ledger **under a lock**, then appends the `consumed` row and unregisters the grant. Two concurrent consumers: exactly one wins; the loser gets `MAINTENANCE_GRANT_REUSED`. |
| Abandonment is visible | Leaving the `offline_maintenance(...)` context unused writes an `abandoned` row; a later attempt to spend that grant refuses with `MAINTENANCE_GRANT_ABANDONED`. It is not revivable. |
| Audit failure is a refusal | If the audit row cannot be written, the capability refuses (`MAINTENANCE_AUDIT_UNAVAILABLE`) rather than authorizing without a record. |
| Ambient environment | The switch is opened and closed by the context manager and the ambient value is restored; no control leaves a global env var set. |

**Refusal codes:** `MAINTENANCE_GRANT_UNISSUED`, `MAINTENANCE_GRANT_INVALID`, `MAINTENANCE_GRANT_MISMATCH`,
`MAINTENANCE_GRANT_EXPIRED`, `MAINTENANCE_GRANT_REUSED`, `MAINTENANCE_GRANT_ABANDONED`,
`MAINTENANCE_NOT_ENABLED`, `MAINTENANCE_REFUSED_ON_PRODUCTION`, `MAINTENANCE_REASON_REQUIRED`,
`MAINTENANCE_AUDIT_UNAVAILABLE`.

**Validation order is part of the contract:** identity → isolation → currency → binding → atomic consume. A
caller can never reach the environment checks with something that was never issued, and can never spend a
grant twice.

**Controls — `tests/g06/test_g06_cp01_r1_capability.py` (14 passed).** Every negative control asserts a
*refusal* **and** that no protected mutation happened (the registry/lifecycle row is byte-identical
afterwards); every positive control asserts that a genuinely issued grant still performs exactly one
mutation on exactly its bound target.

| Class | Control |
| --- | --- |
| forged | a directly constructed grant does not authorize, even with a correct-looking operation/target/reason |
| forged | a grant with an edited operation or target is `MAINTENANCE_GRANT_MISMATCH` |
| forged | an instance whose ledger row carries a different nonce is `MAINTENANCE_GRANT_UNISSUED` |
| forged | an issuance-identity absent from this process is `MAINTENANCE_GRANT_UNISSUED` |
| expired | an issued grant past its TTL is `MAINTENANCE_GRANT_EXPIRED` and the target is unchanged |
| reused | a second consumption is `MAINTENANCE_GRANT_REUSED`; the first mutation stands alone |
| reused | concurrent consumption spends the grant exactly once (one success, one refusal) |
| abandoned | a grant opened unused is `MAINTENANCE_GRANT_ABANDONED` and cannot be revived |
| isolation | with the switch unset, `offline_maintenance(...)` refuses to issue |
| isolation | with a production deployment declared, issuance is refused `MAINTENANCE_REFUSED_ON_PRODUCTION` |
| isolation | the switch is closed again after the context manager exits (ambient environment restored) |
| reason | a missing/short reason is `MAINTENANCE_REASON_REQUIRED` |
| audit | an unwritable audit path refuses instead of authorizing |
| positive | an issued grant performs exactly its one bound mutation and records `mode=maintenance-offline` in the audit trail |

**Boundary kept:** the operator path is unchanged. A verified G01 actor holding `assets:write` authorizes
exactly as before; the maintenance path is an *offline, non-production, single-use* addition to the same
module, not a replacement.

## 2. Indicator / producer evidence correspondence

**Finding (reproduced).** `health_evidence(..., verified_producers_only=True)` trusted `producer` labels
against an allowlist. A fabricated health set carrying `g03-camera-lifecycle` was therefore healthy, and a
G03 *receipt* for one condition could be presented as evidence of another.

**Correction.** A fact counts only after the complete fact has been re-derived from the producer's own
durable record (`G04Lifecycle.verify_health_facts` → `_readback_g03` / `_readback_g02`).

| Element | Mechanism |
| --- | --- |
| Complete-fact readback | The readback compares the **whole** fact — kind, source-record identity, state/availability, observation, scope — with what the producer's store derives, via an explicit `fact_key`. Not "a row exists", not "the digest matches". |
| Producer-subsystem kind separation | A G03 `capture_id` readback only ever derives G03's own fact kinds (`inference_degraded`, `capture_*`); a G02 `event_id` readback only G02 handoff facts. A receipt for one condition cannot establish another (`PRODUCER_EVIDENCE_MISMATCH`). |
| Source-record identity | The fact's `source_record_id` must be the record its evidence names. |
| Missing evidence names the dependency | No `provenance.evidence.capture_id` / `event_id`, or no durable row behind it ⇒ the fact is unverifiable, and unverifiable never makes a node healthy (`SENSOR_PRODUCER_UNAVAILABLE`). |
| Node scope from authoritative assignment | Scope comes from `g04_node_assignment` (`assign_node(...)`, `device:manage`, revocable), not from a fixture map and not from the caller. An unassigned node is `NODE_NOT_ASSIGNED`. |
| Fail-closed before scope | The `verified_facts` gate runs before the scope check, so an unreadback fact can never appear as a "foreign" fact that a caller might explain away. |
| Fixture isolation | The relaxed/synthetic mode is opt-in, is recorded in the payload (`verified_producers_only is False`), and can never be the product default. |
| No parallel truth | Same lifecycle, same store, same permissions. The fix is a readback, not a new health authority. |

**Controls — `tests/g06/test_g06_cp02_r1_correspondence.py` (21 passed)** plus the CP02 alert controls that
already pinned the surrounding behaviour (`tests/g06/test_g06_cp02_alerts.py`, 23 passed).

| Class | Control |
| --- | --- |
| negative | a complete fabricated health set under an allowlisted producer label is not healthy |
| negative | a real capture's receipt re-pointed at a different fact kind is `PRODUCER_EVIDENCE_MISMATCH` |
| negative | a fabricated digest for a real capture is refused |
| negative | a fact whose `source_record_id` is not the capture its evidence names is refused |
| negative | a G02 fact with no durable handoff behind it is refused |
| negative | a producer with no durable record at all ⇒ `SENSOR_PRODUCER_UNAVAILABLE`, node never green |
| negative | a node with no authoritative assignment ⇒ `NODE_NOT_ASSIGNED` |
| negative | a revoked assignment stops the indicator on the next evaluation |
| negative | evidence from another scope is refused even when the capture is real |
| negative | a relaxed/synthetic evaluation is reported as such and never as a product green |
| positive | a genuinely issued capture with matching evidence is verified, and the readback records the receipt digest and stage |
| positive | a genuinely issued G02 handoff with matching evidence is verified |
| positive | a verified indicator reports `producer_readback = {verified, sensor_producer, unverifiable_producers}` so the caller can see *what* was checked |

## 3. What changed in the product

| File | Change |
| --- | --- |
| `services/g01/operational_authority.py` | issuer/ledger/nonce lifecycle, `_require_issued`, guard-on-consume, abandonment rows; `offline_maintenance` audits its own issue/abandon |
| `services/g04/constants.py` | `PERMISSION_DEVICE`, `PRODUCER_EVIDENCE_MISMATCH`, `SENSOR_PRODUCER_UNAVAILABLE`, `NODE_NOT_ASSIGNED` |
| `services/g04/facts.py` | `fact_key`, `verified_facts=` fail-closed path |
| `services/g04/store.py` | `g04_node_assignment` table with assign/revoke/query |
| `services/g04/lifecycle.py` | `assign_node`, `revoke_node`, `node_scope`, `verify_health_facts`, `_readback_g03`, `_readback_g02`, `producer_readback`; source-record/handoff identity checks |
| `services/g04/a6.py` | `assign-node` stage; campaign population pin 55 → 59 opens |
| `tests/g04/*`, `tests/g06/test_g06_cp02_alerts.py` | the strict-mode controls now assign the node authoritatively instead of declaring a fixture map; A6 pins move together with the stage list |

## 4. Evidence class

| Class | Count |
| --- | --- |
| executed and passed (R1 controls) | 35 (14 capability + 21 correspondence) |
| negative controls that assert a refusal **and** an unchanged target | 20 |
| positive controls that assert the capability still works | 3 |
| real model inference / real camera capture / real push delivery | **0 — none is claimed** |
| environment-blocked | the real G03 inference stage (`torch`/`ultralytics` absent); see the CP00 ledger §3 |

## 5. Regression after the corrections

```
tests/g06 tests/g04                → 187 passed          (corrections alone)
combined regression (see CP00 §4)  → 830 passed, 26 skipped, 0 failed
```

One contamination was found and removed while producing this evidence: an early version of the CP04
revocation control revoked the **process-wide** session of the accepted authority, which left a revoked
principal behind for every later suite in the same interpreter (`tests/test_api_smoke.py` failed with
`session was revoked`). The control now runs against its own accepted authority over a temporary database on
the same product code path (`_authority` injection, real login, real `revoke_session`), and the combined
regression is green again. A test that changes shared durable state is a defect in the test, not a pass.
