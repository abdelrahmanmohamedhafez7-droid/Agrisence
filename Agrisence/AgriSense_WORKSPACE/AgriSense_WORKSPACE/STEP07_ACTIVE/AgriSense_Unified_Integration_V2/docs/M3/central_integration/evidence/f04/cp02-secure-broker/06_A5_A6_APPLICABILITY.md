# CP02 Stage B — A5 / A6 Applicability After Secure Broker Delivery

> **SUPERSEDED by `05_A5_A6_DISPOSITION.md`.** This document was written from the CP01
> summaries. `05_A5_A6_DISPOSITION.md` rebuilds the disposition from the authoritative
> requirement texts (`02_CENTRAL_DECISIONS_AND_REUSE_QUALIFICATIONS.md` and
> `05_authority_map.md` §5.4) and from CP02-R1's closed item K. Where the two differ, **`05`
> governs.** This file is retained unedited as the historical record of the earlier
> reasoning, per the instruction to preserve completed work rather than overwrite it.


**Scope of this document.** CP02 added a real-broker delivery path to F04. The question this
document answers is narrow and must not be inflated: *does CP02's new delivery path change
what A5 (downstream applicable reuse) and A6 (`A6_INT_01` strict connection reconciliation)
would have to prove — and does CP02 close either of them?*

**Answer, stated up front:** CP02 does not close A5 and does not close `A6_INT_01`. It adds
one new *input channel* whose provenance now has to be reconcilable, and it closes one of the
two CP01-R1 blockers that stood in the way of a broker path existing at all. Everything else
is carried unchanged.

This document exists because CP01 attributed A6 evidence to
`tests/test_f02_b3_2_s3_r18_a06.py`, which Central correctly found does not contain
strict-connection-reconciliation controls. That attribution error must not recur here: every
claim below names the file and test that actually carries it, and non-claims are listed
separately.

---

## 1. What CP01-R1 left open at the broker boundary

CP01-R1 recorded the broker path as blocked by two specific defects, in
`docs/M3/central_integration/evidence/f04/cp01-r1-connected-boundary/REMAINING_OBLIGATIONS.md`:

| Obligation | CP01-R1 state |
|---|---|
| Mosquitto auth-plugin principal verifier | deferred to CP02 |
| Relaxation of the CP01-R1 broker-context refusal | deferred; only together with that verifier |

The blocking fact was mechanical: `derive_f02_principal()` **refuses** broker-authenticated
contexts. An adapter alone could therefore not produce an honest broker→F02 success, because
the principal that F02 would hear about could not be derived from a broker-delivered
observation at all.

## 2. What CP02 actually changed

| Change | Where | Consequence for A5/A6 |
|---|---|---|
| Broker principal verifier | `iot/f04_broker_verifier.py` | Turns a TLS peer subject into a principal using **server-side** enrollment. A5's reuse basis now includes a provenance source it did not have. |
| Scoped relaxation of the refusal | `iot/f04_principal.py` | The refusal is not deleted; it is relaxed **only** for contexts the verifier can attest. An unattested broker claim is still refused. |
| MQTT adapter | `iot/f04_mqtt_adapter.py` | Delivers bytes and a *connection* attribution. It does not decide authority. |
| TLS/ACL deployment material | `iot/f04_tls.py`, `scripts/f04_broker/broker_harness.py` | Per-identity scope, proven by the broker's own journal rather than by the client's belief. |

The critical structural point for A6: **the new channel produces observations, not decisions.**
An admitted delivery still passes through the same `ConnectedAuthorityCoordinator` lease as any
simulated delivery. CP02 did not add a second admission path, so A6's reconciliation subjects
are unchanged in kind — they gained a new *source* of disagreement (broker attestation vs.
F02 enrollment vs. ledger record), not a new *class* of disagreement.

## 3. A6 — `A6_INT_01` strict connection reconciliation

**Status after CP02: still `OPEN_BLOCKING_APPLICABLE_REUSE`. NOT closed.**

CP02 adds evidence *relevant* to A6 without satisfying it. The distinction matters, so it is
drawn explicitly.

### 3.1 What CP02 does establish (with the carrying control)

| Claim | Carrying control |
|---|---|
| The broker cannot attest a publisher for a retained delivery, and the adapter **refuses** it by name rather than accepting an unattributable observation. | `tests/test_f04_broker_integration.py::test_R5_a_retained_upstream_message_is_identifiable_and_refusable`; adapter `_convert` refusal text quoted in §6 |
| A reconnect does not fabricate continuity: resumption is claimed only when the broker returns `session_present=True`. | `tests/test_f04_mqtt_reconnect.py::test_R6_out_of_order_arrival_is_reported_as_arrival_order_not_as_a_gap`, `::test_R6_a_duplicate_sequence_is_delivered_and_deduplicated_downstream` |
| `session_expiry_s=0` cannot resume, and the evidence says so instead of asserting resumption. | `tests/test_f04_mqtt_reconnect.py::test_session_expiry_zero_means_no_resume_is_possible` |
| A broker killed mid-dispatch surfaces as an **interrupted** outcome, never as `"refused"`. | `tests/test_f04_mqtt_reconnect.py::test_R7_a_broker_killed_mid_dispatch_is_interruption_not_refusal` |
| Absent F02 authority surfaces as non-retryable **reconciliation**, never as a clean-looking rejection. | `tests/test_f04_connected_authority.py::test_ambiguous_authority_is_non_retryable_reconciliation` |
| A command whose `command_id` is not durable surfaces as `ReconciliationRequired(subject='no_durable_command')`, not as a refusal from three layers down. | `tests/test_f04_connected_authority.py`; mutant-verified (`no_durable_command` guard) |

### 3.2 What CP02 does **not** establish

These are the parts of strict connection reconciliation that a delivery adapter cannot
reach, and CP02 does not claim them:

- **Unmatched attestations.** CP02 proves that *a* delivery the verifier can attest is
  accepted and that an *unattributable* one is refused. It does **not** prove that every
  possible unmatched attestation is rejected — no finite test reaches that quantifier.
- **Contradictory records.** Where broker attestation, F02 enrollment and the ledger disagree
  in ways CP02 never constructed, the reconciliation outcome is unproven.
- **Parent/child population conservation.** As CP01-R1 already recorded: test-node
  conservation is not connection-population conservation. CP02 does not change this.
- **Clean-host broker reproducibility.** The broker used here is a locally built
  Mosquitto 2.0.23 invoked through `F04_MOSQUITTO`; this is reproducible in *this*
  environment and is not a portability claim.

### 3.3 Why this is the honest disposition

A6 is about reconciliation of populations under adversarial disagreement. CP02's broker path
supplies a **well-formed, attestable** input channel plus refusals for the specific
malformed cases it constructs. That is a precondition for A6 evidence to be *collectable*;
it is not A6 evidence. Marking `A6_INT_01` closed on the strength of CP02 would repeat exactly
the CP01 attribution error in a new place.

## 4. A5 — downstream applicable reuse

**Status after CP02: unchanged, open. No new reuse claim is made.**

A5's question is whether downstream F02/F03 work can rely on F04's artifacts without
re-deriving them. CP02 keeps the existing A5 basis intact, and that is verifiable rather than
asserted: the pinned protected blobs are **unchanged**.

`tests/test_f04_reuse_predicates.py::test_a5_relevant_blobs_are_unchanged_by_cp02` enforces
this in-process. Verified 2026-12-11 at HEAD `cea62253` (git blob prefixes):

```
iot/f01_contracts.py         33b3d633      iot/f03_connected.py        5142eea4
iot/f02_ingest.py            8d42790c      iot/f03_schema.py           076f9773
iot/f02_b23_executor.py      0e5c803f      iot/f03_wire.py             da9f8d5b
iot/f02_b23_validation.py    2b903ade      iot/f03_ledger.py           c7f87495
iot/f02_sessions.py          bcead1bf      iot/f03_outbox.py           4b8340b9
rules/common.py              dd94c671      rules/rule3_dynamic.py      5e898d12
```

All thirteen match the recorded pins. **CP02 touches no F01/F02/F03 source and no rules
source.** The new reuse surface CP02 *adds* is F04-internal (verifier, adapter, TLS material),
and it is not offered as a downstream reuse artifact.

The one A5 item that is a governance act, not an evidence act, remains exactly as CP01-R1
left it:

| Item | Status |
|---|---|
| `A5_R1_Q02` lane Central acceptance | **PENDING** — governance act, not claimed by CP02 |

## 5. Carried obligations — unchanged by CP02

Nothing below moved. Listed so that CP02's completion is not misread as progress on them.

| Item | Status |
|---|---|
| `RT02` | open |
| A2 downstream applicable reuse | open |
| A4 downstream applicable reuse | open |
| Continuous device lifecycle | open — not started |
| Camera command stub | open — not started |
| Independent pump and window resources | open |
| Water accounting and recovery | open |
| Integrated F04/F05 acceptance | open |
| `A6_INT_01` strict reconciliation | **OPEN_BLOCKING_APPLICABLE_REUSE** |
| `B23_SPECIFIC_NEGATIVE_CAUSE` | NOT established; `ACTUAL_WORKER_ENTRY_REFUSAL = OWNERSHIP_GATE` preserved |
| A7 integration | PROHIBITED — not reopened by CP02 |
| Nighttime ventilation policy question | unresolved, explicitly carried |
| Historical docstring citing `test_B_nighttime_ventilation_is_not_forced_open` | inaccurate, preserved, not fixed |
| Physical actuation | unauthorized |

## 6. Adapter refusals that carry these claims

Quoted so the claim is checkable against the source rather than trusted:

```
the broker could not attest a publisher for <topic!r>: the delivery has no live
authenticated connection (retain=<bool>); a retained or unattributable message
is not a live observation
```

This is raised from exactly one place (`iot/f04_mqtt_adapter.py`, the `_convert`
guard when the broker supplies no `connection_id`), and the verifier-failure path
reuses the same opening clause. Note the refusal is keyed on the **topic** the
broker named, not on a command id: the adapter has no command to name at that
point, and inventing one would be a fabricated attribution.

The subject names that make these outcomes *distinguishable* in evidence rather than looking
like clean rejections:

```
f02_authority_unavailable        no F02 executor attached; authority cannot be established
no_durable_command               a command_id with no durable ledger record
authority_moved_inside_lease     authority changed between read and consumption
persisted_issue_wire_digest_mismatch / persisted_issue_wire_unreadable
                                 the durable wire record is not what it claims
```

## 7. Schema posture — unchanged

| Item | Status |
|---|---|
| `F04_SCHEMA_POSTURE` | `REFUSE_INCOMPATIBLE_SCHEMA_NO_AUTOMATIC_MIGRATION` — unchanged |
| F03 ledger version | 9 — unchanged |
| New persistent F04 schema in CP02 | **none** |
| Transport-owned store | still not justified — CP02's QoS-1 in-flight state was handled without one |

CP02 added no migration, no new table and no new ledger version. The reconnect work (R6/R7)
was completed without a transport-owned store, so the conditional escape hatch CP01-R1
reserved ("if QoS-1 in-flight state needs one, it returns a separate authorized schema
decision") was **not** triggered.

## 8. Explicit non-claims

CP02, on the evidence in this packet, does **not** claim:

- F04 overall acceptance, or F04 physical readiness;
- `A6_INT_01` closure, or A5 lane acceptance;
- broker delivery being production security — the harness is loopback-only, TLS 1.2 floor,
  per-identity ACLs, and that is a *control* posture, not an audit;
- that a passing positive control proves all malformed or unmatched attestations are
  rejected;
- that simulated identity is broker-authenticated delivery, or that a dataclass is
  cryptographic authentication;
- that test-node conservation is connection-population conservation;
- A7 integration of any kind.
