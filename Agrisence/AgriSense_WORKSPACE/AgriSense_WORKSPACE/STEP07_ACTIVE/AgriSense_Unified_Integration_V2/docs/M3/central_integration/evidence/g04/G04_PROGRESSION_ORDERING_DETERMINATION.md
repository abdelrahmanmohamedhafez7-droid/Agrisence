# G04 progression — ordering determination (no G04 implementation started)

Directive: bounded G04 engineering may proceed **only if the governing milestone ordering permits
this deferred gate**; otherwise return the precise owner authorization required, without another
G03 implementation cycle. This document answers that question from the governing texts, audits the
pinned P7 handoff as instructed, and returns the authorization list.

**Determination: `G04_BOUNDED_EXECUTABLE_ENGINEERING_NOT_AUTHORIZED_UNDER_CURRENT_ORDERING`.**
No G04 code, schema, route, worker, provider or notification path was written. G04 remains
`G04_STARTED=FALSE`. What *is* permitted today — and was done — is the read-only handoff audit.

Machine record: `G04_PROGRESSION_ORDERING_DETERMINATION.json`; P7 audit:
`P7_HANDOFF_AUDIT.json` (derived by `audit_p7_handoff.py`).

---

## 1. What the governing documents actually say

**Master plan V4 §9.1 (dependency path and legitimate acceleration):**

> `Resume → S2 owner record → S3 → S4 → S5 → B4 → F02-C → F03 → F04 → F05 → G01..G06 → SW release`

> "G workstreams can overlap only where their required contracts and data ownership are fixed and
> **there is explicit authorization**: schema/repository and auth design, GUI/contract preparation,
> camera/alerts **designs**, runtime verification. **Integration of actual executable G changes
> still follows dependencies and independent checkpoints.**"

Two consequences follow directly. First, the permitted overlap list is *design and preparation*,
not executable integration. Second, even that overlap requires **explicit authorization** that the
present directive does not supply — the directive conditions G04 on the ordering, and the ordering
says executable integration is sequential.

**Master plan V4, Gate SW:** "All applicable backend milestones complete: S3–S5, B4, F02-C,
F03–F05, **G01–G06**…". So the G series is one gate with six milestones; G03's canonical
qualification is not a separate optional annex to it.

**P7 handoff status (`STATUS.md`, `FINAL_CENTRAL_HANDOFF.md` at `dbad70eb…`):** CP04 is
`ACCEPTED_BOUNDED`; **CP05 is pending Independent Central review**; "General Central acceptance and
integrated G04 acceptance remain pending"; and "The accepted P6 durable receipt contract is a
required Central dependency; CP04's `P6ReceiptFixture` v2 is synthetic evidence and cannot
substitute for it."

**P7 `CENTRAL_ADOPTION_PLAN.md` — the ordered gates for any G04 adoption** (all eleven headings are
extracted verbatim into the audit record):

| gate | owner | stop condition that binds here |
|---|---|---|
| 0. Independent CP05 disposition | Independent Central | "without that review, CP05 remains a candidate; do not infer General Central or G04 acceptance" |
| 1. Freeze owner-approved contract versions | Central contract owners for P2, P4, P5/G01, **P6/G03** | proposals stay proposals until their owners adopt them |
| 2. Production identity, scope, recipient authority | P5/G01 owner + Central security | synthetic principals/grants are not production authority |
| 3. Adopt P2 lifecycle/API semantics | P2 API owner | `p2-g04-proposed/1.0.0` authorizes no route behavior |
| 4. Adopt the authoritative P6/G03 durable receipt contract | **P6/G03 owner** + data-integrity review | "CP04 `P6ReceiptFixture` v2 … cannot substitute" |
| 6. Cross-lane interoperability | Central architecture + owners | SQLite candidates do not establish atomicity/runtime/reliability |
| 7. Implement only in Central-owned integration paths | designated maintainers | "this P7 handoff does not authorize edits to shared production paths, owner databases, migrations, dependencies, CI/deployment, or other lanes" |
| 9. Independent Central integrated-G04 decision | Independent Central only | official P7 ref may not advance without it |

**P7 `CP02_INTEGRATION_PREREQUISITES.md`:** before any source integration, "source owners must
approve exact producer schema/ref/version and delivery/receipt semantics for tank/water-source,
pump-result/no-flow, ventilation window/position, **camera capture, inference/diagnosis**…". G02's
durable handoffs and G03's scoped projection are exactly such producer seams, and their *G04-side*
consumption contracts are not adopted.

## 2. The P7 handoff audit that was performed (read-only, no adoption)

Pinned source `parallel/p7-g04-alerts-notifications @ dbad70eb21ea8e12644b78b600b69e34ee35cf97`,
read from the local object database, never advanced:

| check | result |
|---|---|
| `HANDOFF_MANIFEST.json` sha256 | `4e9ffb4d43254d0abf95893340c818aab4b5768e1ad924ac76ac91ebf932ff72` |
| sidecar `HANDOFF_MANIFEST_SHA256.txt` matches the manifest | **yes** |
| manifest entries re-derived from the ref's own objects (mode, blob, bytes, sha256) | **746 / 746 verified, 0 mismatched, 0 missing** |
| interface register versioned identifiers | **18**, e.g. `p7-cp02-synthetic-policy/1`, `p7-cp03-synthetic-outbox-policy/2`, `p7-cp04-synthetic-indicator-policy/2`, `p7-cp04-p6-receipt-fixture/2` |
| do those identifiers claim production contracts? | **no** — every one is `synthetic`/`fixture` classed, matching gate 1 and gate 4 stop conditions |
| path allowlist | three roots only: `docs/M3/parallel/P7-alerts-notifications/**`, `scripts/parallel/p7_alerts_notifications/**`, `tests/parallel/p7_alerts_notifications/**` |
| adoption performed | **none**; zero files written from the ref |
| files consumed from P7 into this lane | **none** |

Verdict: `P7_HANDOFF_CONSISTENT_CANDIDATE_NOT_ACCEPTED`. The handoff is internally consistent and
auditably complete; it is a *candidate*, and its own gates 0–9 are open.

## 3. Therefore: the precise owner authorization required

Nothing below is inferred or negotiable by the implementer. Each item is a decision only its named
owner can make, and all are required before any G04 executable work:

1. **Milestone-overlap authorization under V4 §9.1** — from the owner (or Central acting with
   owner authority), explicitly stating that *ordinary executable G04 changes* may proceed while
   `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED`, naming the deferred gate, and confirming that
   canonical A06 remains mandatory before Gate SW and final integrated acceptance. Without this the
   plan's own precondition ("there is explicit authorization") is unmet.
2. **Independent Central disposition of P7 CP05** (adoption gate 0). Until then P7 is CP04
   `ACCEPTED_BOUNDED` only, and consuming CP05 or its interfaces would build on an unaccepted
   candidate.
3. **P6/G03 durable-receipt contract decision** (adoption gate 4, owner: P6/G03 with data-integrity
   review) — either the accepted contract pin, or an explicit written scope that G04 consumes only
   *G03's accepted scoped result projection and G02's accepted durable handoffs*, with no
   receipt-backed indicator promotion.
4. **P2 / P4 / P5-G01 contract pins** (gates 1–3) or an explicit bounded scope that excludes those
   seams: no route/API adoption, no device-output or fault-semantics adoption, no recipient
   authority beyond the accepted G01 authority already in the lane.
5. **Path grant** (gate 7 says the P7 handoff authorizes no shared-path edits). The owner must name
   the surfaces G04 may touch — e.g. new `services/g04/**`, `tests/g04/**`,
   `docs/M3/central_integration/evidence/g04/**` — and confirm that no accepted G01/G02/G03
   producer, schema, migration or dependency may be modified.
6. **Non-enablement confirmation** — the G04 plan row requires "Real external push provider
   delivery only if configured and tested": the owner must state that no external delivery channel
   is activated, `PHYSICAL_ENABLEMENT=FALSE`, `TERM1_ACCEPTED=FALSE`, and that no protected ref
   (`main`, `parallel/central-integration`, `parallel/p1-runtime-recovery`, P6, P7) may advance.
7. **Acceptance-order statement** — because Gate SW requires G01–G06 complete and canonical A06 is
   environment-blocked, the owner should confirm whether G04 bounded evidence will be accepted
   *before* canonical A06 closes (deferred-gate acceptance) or only after. That decision determines
   whether G04 evidence is even admissible now.

Once items 1–7 exist, bounded G04 work can begin immediately against the audited P7 candidate and
the already-accepted G02/G03 seams — with no further G03 cycle, which is what the directive
requires.

## 4. What was deliberately not done

* No G04 implementation, schema, migration, route, worker, provider integration, or notification
  delivery.
* No P7 adoption, no copy of P7 files into the lane, no protected-ref advance (P7 official ref read
  at `dbad70eb…` only).
* No duplication of accepted producers; no cross-scope data exposure; no external channel.
* No G03 reopening; canonical A06 recorded as deferred (see
  `G03_CANONICAL_A06_DEFERRED_QUALIFICATION.md`).
* Model limitations, runtime deviation, unqualified canonical identity, the carried
  concurrent-upload intermittency and all prior accepted evidence are preserved byte-identically.
