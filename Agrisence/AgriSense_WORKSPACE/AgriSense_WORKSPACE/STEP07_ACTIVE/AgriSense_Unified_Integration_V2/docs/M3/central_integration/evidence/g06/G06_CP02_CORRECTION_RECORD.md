# G06 CP02 — G04 closure at true boundaries (correction record)

**Directive:** GC-G06-S01, checkpoint CP02.
**Status of this document:** additive candidate evidence. No acceptance flag moves.
**Flags carried unchanged:** `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED`, `GATE_SW_ACCEPTED=FALSE`,
`GATE_FULL_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`, `PHYSICAL_ENABLEMENT=FALSE`,
`G04_ACCEPTED=FALSE_PENDING_INTEGRATED_QUALIFICATION`.

G04's five outstanding obligations are corrected **in the candidate**, at the boundary where each one
actually failed. Nothing was made green by widening a threshold or by relaxing a qualifier.

## 1. Alert-specific permission contract

**Finding.** G04 borrowed `inventory:read` and `device:manage`. A principal holding an unrelated
permission was therefore admitted to an alert operation, and the dependency register carried the gap.

**Correction.** A reviewed, alert-specific permission family was added to the accepted G01 matrix with
an explicit role decision:

| Permission | Owner | Operator | Viewer |
| --- | --- | --- | --- |
| `alerts:read` | ✓ | ✓ | ✓ |
| `alerts:act` | ✓ | ✓ | — |
| `notifications:manage` | ✓ | — | — |

`services/g04/constants.py` now binds `PERMISSION_READ/ACT/NOTIFY` to these and G04 borrows nothing.
Registering or revoking a recipient is administrative (`notifications:manage`), acknowledging,
resolving and muting are operational (`alerts:act`). No broad grant was issued: the operator role did
**not** gain recipient administration, and the viewer role did **not** gain any action.

## 2. Authoritative health-fact provenance

**Finding.** `health_evidence` believed `fact.provenance["producer"]`. A caller could assert
`producer="g03-camera-lifecycle"` and be believed; a caller-provided label is a claim, not proof of
origin.

**Correction.**

* `ProducerContract` now distinguishes **verified** producers (`g03-camera-lifecycle`,
  `g02-durable-scheduler`, whose durable records G04 can re-read) from **unverifiable** ones
  (`f01-sensor-gateway`, `f02c-*`), which are admitted as attention evidence only;
* a verified producer's fact must carry evidence (`capture_id` + receipt digest, or a durable G02
  handoff `event_id`), and `AlertLifecycle._verify_producer_evidence` **re-derives** it from the
  producer's own store: the receipt digest must equal the durable receipt's, the scope must correspond,
  and the G02 event must exist in the durable ledger;
* `health_evidence(..., verified_producers_only=True)` excludes unverifiable producers from health, so
  an unverifiable producer can never produce a healthy node. `strict_provenance` defaults to **True**
  in the accepted lifecycle; the synthetic fixture harness declares the relaxed mode explicitly, in
  one place, and the relaxation is visible in the evidence rather than hidden in a default.

## 3. Exact node / farm / plot / device scope correspondence

**Finding.** An indicator intent could be computed over evidence from another scope, or over evidence
that declared no scope at all, and still be reported as that node's state.

**Correction.** When a node→(farm, plot) map is configured, an undeclared node is
`NODE_SCOPE_UNDECLARED` and a mismatched request is `SCOPE_MISMATCH`. Without a map, the evidence may
declare the scope only **unanimously** — one farm/plot across every fact; a mixed set is
`SCOPE_MISMATCH` and an undeclared set cannot be reported on. The intent records the scope it was
bound to in `detail.node_scope`.

## 4. A valid claim and recipient authority at dispatch, with an absolute bound

**Finding.** Delivery was fenced by lease, but nothing bounded how old a claim could be, and a
recipient's authority was checked at registration rather than at dispatch.

**Correction.** `G04Store.settle_stale_claims(ttl_s=NOTIFICATION_CLAIM_TTL_S)` runs at the start of
every worker pass: any notification older than the absolute bound is settled **terminally**
(`TERMINAL_FAILED`, `terminal_reason=CLAIM_EXPIRED`) with its own audit row, before anything is
claimed. It is a system settlement, not a fabricated worker completion — no lease is pretended to be
held. `_dispatch_permitted` re-validates the recipient and its authority at dispatch, so a revoked
recipient is refused rather than delivered to.

## 5. Critical precedence

**Finding.** At equal readiness, claim order was `next_attempt_utc, notification_id`; a routine
notification could be dispatched ahead of a critical one.

**Correction.** `claim_due` orders by alert severity first (`S1` before `S2` before the rest), then by
readiness. This is a precedence, not a retry priority.

## 6. Exact change inventory

| File | Change |
| --- | --- |
| `services/g01/identity.py` | three alert-family permissions with an explicit role decision |
| `services/g04/constants.py` | `PERMISSION_*` rebound; `PRODUCER_UNVERIFIED`, `NODE_SCOPE_UNDECLARED`, `CLAIM_EXPIRED`; `NOTIFICATION_CLAIM_TTL_S`; `VERIFIED_PRODUCERS` / `UNVERIFIED_PRODUCERS` |
| `services/g04/authority.py` | `ProducerContract.require(..., strict=)`; `origin_state`; `describe()` publishes the verified/unverified split |
| `services/g04/facts.py` | `health_evidence(..., verified_producers_only=)` with an `unverified` bucket; derived facts carry the evidence they were derived from; `healthy` is False when anything is unverified |
| `services/g04/lifecycle.py` | `strict_provenance`, `node_scopes`, `_verify_producer_evidence`, node/scope correspondence, claim-expiry settlement, `PERMISSION_NOTIFY` for recipient administration |
| `services/g04/store.py` | `settle_stale_claims`; severity-first `claim_due` ordering |
| `services/g04/a6.py` | campaign population pin **53 → 56** (three additional durable operations are now declared, not hidden) |
| `tests/g04/_support.py`, `tests/g04/test_g04_a6.py` | fixture authority grants the alert family; the fixture declares the relaxed provenance mode explicitly; the pin assertion follows the declared population |

**What was not changed:** no threshold, no preprocessing, no severity mapping, no dedup/storm policy,
no receipt contract, no G03 read boundary, and no `facts.py` refusal was relaxed. `verified_receipt`
and the G03 projection contract are reused exactly as G03 published them; no new export was added to
G03.

## 7. Controls executed for this checkpoint (`tests/g06/test_g06_cp02_alerts.py`, 20 passed)

| Boundary | Control |
| --- | --- |
| permission family | `test_the_alert_permissions_are_their_own_reviewed_family` |
| no borrowed permission | `test_an_unrelated_permission_does_not_admit_an_alert_action` |
| read / act / administer are distinct | `test_reading_acting_and_administering_are_three_different_grants` |
| label is not proof | `test_a_label_without_durable_evidence_is_refused` |
| fabricated digest | `test_fabricated_evidence_for_a_real_capture_is_refused` |
| wrong scope | `test_evidence_from_another_scope_is_refused_even_when_the_capture_is_real` |
| genuine evidence admitted | `test_genuine_g03_evidence_is_admitted_and_the_alert_records_its_origin` |
| forged G02 event | `test_a_g02_fact_with_no_durable_handoff_is_refused` |
| ledger out of reach | `test_a_g02_fact_cannot_be_admitted_without_its_ledger_in_reach` |
| unverified producer never healthy | `test_an_unverifiable_producer_can_never_make_a_node_healthy` |
| strict is the default | `test_the_relaxed_fixture_mode_is_declared_and_never_the_product_default` |
| node correspondence | `test_a_node_must_correspond_to_the_scope_it_reports_on` |
| mixed scopes | `test_evidence_from_two_scopes_has_no_correspondence_to_attest_to` |
| undeclared scope | `test_evidence_that_declares_no_scope_cannot_support_a_claim` |
| bound scope | `test_an_indicator_is_bound_to_the_scope_the_evidence_declares` |
| absolute claim bound | `test_a_claim_past_the_absolute_bound_is_settled_not_delivered` |
| inside the bound | `test_within_the_bound_the_claim_proceeds_normally` |
| no provider, no delivery | `test_no_delivery_is_claimed_without_a_configured_provider` |
| revoked recipient | `test_a_revoked_recipient_is_refused_at_dispatch_not_delivered` |
| critical precedence | `test_a_critical_claim_is_dispatched_before_a_routine_one` |

## 8. Evidence class

| Class | Count |
| --- | --- |
| executed and passed (CP02 controls) | 20 |
| of which on synthetic fixture authority and fixture G03/G02 allocations | 20 |
| real notification delivery | **0 — no authorized provider exists in this candidate, and none is claimed** |
| environment-blocked | real G03 inference and real camera capture (`torch`/`ultralytics` absent) |
| not executed | none claimed |

A `provider_unavailable` outcome is reported as `provider_unavailable`. Nothing in this checkpoint is
a receipt-backed or delivery-backed indicator, and no real alert was delivered to any recipient.

## 9. Regression evidence

```
tests/g04                                    → 108 passed
combined (g01, g02, g04, g05, g06, core lifecycle, phase3 workflow, m3-c workflow, api smoke)
                                             → 768 passed, 26 skipped
```

The A6 population pin moved 53 → 55 → 56 across the two CP02 steps (provenance re-derivation, then
claim-expiry settlement). The pin exists so that a drift in control flow fails the verdict instead of
quietly changing what was reconciled; the increase is *reported*, not absorbed.
