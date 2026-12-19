# CP05 — P6 camera interface conformance, and the P7 producer-side handoff

**Lane** GC-G02 (durable scheduler) · **Stage** S03 · **Checkpoint** CP05
**Branch** `arena/92fe256e-agrisence` · **Base for this checkpoint** `f5fefe3b` (CP04)
**Consumed lanes (read-only, by pin):** P6 `parallel/p6-g03-camera-inference` @
`d14cd7a4b8fbd6537912ef7c57d79a3f92d53de1`, P7 `parallel/p7-g04-alerts-notifications` @
`dbad70eb21ea8e12644b78b600b69e34ee35cf97`.
Neither lane is merged, checked out, or imported as a running service. Everything below is
read from the pinned **Git objects**, and nothing in the scheduler's behaviour depends on a
lane's working tree.

---

## 1. What Central found in S02, and what CP05 does about it

| # | S02 finding | CP05 answer | Named control |
|---|---|---|---|
| 1 | Camera "readiness" was *a module name imports*. `AGRISENSE_G03_CAMERA_CONSUMER=json` made the scheduler report an installed consumer, and the request was promoted to `issued` with an effect receipt. | Readiness now requires two independent facts: the **pinned P6 interface verifies** from the Git object database, **and** a G03 consumer exists. The second is false by construction (`G03_STARTED = False`), so the only reportable consumer state is `UNAVAILABLE`. An arbitrary importable module is refused **by name** (`CONSUMER_MODULE_REFUSED`) and recorded as the reason. | `test_an_importable_module_is_refused_by_name_not_promoted`, `test_a_module_name_is_not_a_camera_consumer_and_cannot_mint_an_effect` |
| 2 | The request identity was a random token per call, so the same occurrence could mint several requests, and a repeat could rewrite the row. | `request_identity(job)` = `sha256(contract_version‖job_id‖capture_id)[:20]`; `record_camera_request` returns the **read-back** row, so a repeat reads what exists instead of overwriting it. Dedup is a primary key, not a promise. | `test_the_request_identity_is_stable_and_creation_is_one_time` |
| 3 | The stored request did not match the binding the pinned interface declares. | The row's detail carries the full `CaptureBinding` (`capture_id`, `resource_scope`, `job_id`, `lease_id`, `expires_at`), the contract version (`g02-camera-request/1`), and the pin verification result — verified or the exact code why not. | `test_the_request_carries_the_pinned_capture_binding`, `test_the_pinned_interface_verifies_and_reports_its_own_maturity` |
| 4 | A *pending* request was indistinguishable from a produced capture. | The detail states `image_state=NONE`, `inference_state=NONE`, `delivery=NOT_AUTHORIZED`, and the outcome is `blocked / CAMERA_CONSUMER_UNAVAILABLE` with **no receipt**. Reconciliation is a read that promotes nothing. | `test_a_pending_request_is_not_an_effect_and_fabricates_nothing`, `test_reconciliation_reads_requests_and_promotes_none_of_them` |
| 5 | Terminal and uncertain outcomes were durable in the scheduler but never offered to any consumer; the producer half of P7 did not exist. | `services/g02/handoff.py` emits a versioned, scoped, attributable event into this allocation's **own durable audit state**, with an exact crosswalk from outcome to kind, and it delivers nothing. | `test_a_blocked_outcome_is_offered_exactly_once` and the P7 group (§3) |
| 6 | Audit ids were random, so a re-emitted handoff produced duplicate events. | The audit id is derived from the event identity (`handoff:<event_id>`) and inserted with `ON CONFLICT DO NOTHING`; the event id is a digest over version, kind, job, attempt, fence, outcome code and effect state. | `test_re_emission_is_deduplicated_by_identity`, `test_the_handoff_survives_a_restart_and_stays_deduplicated` |

---

## 2. P6 conformance — clause by clause

The register states, in its own header, that **all entries are PROPOSED / NONDEPLOYABLE**.
`camera_contract.resolve()` returns `status = PROPOSED_NONDEPLOYABLE`; the scheduler reports
that maturity and never upgrades it on P6's behalf. A request built against a proposed
contract is a *pending request under a proposed contract*, which is exactly what the durable
row says.

| P6 clause (IF-G02-01 unless noted) | G02 implementation | Control |
|---|---|---|
| `CaptureBinding` = `capture_id, resource_scope, job_id, lease_id, expires_at` | `camera.capture_binding()` builds exactly these five fields; the register's field list is also read from the pinned blob, so a changed interface raises `P6_INTERFACE_FIELDS_CHANGED` instead of being half-satisfied | `test_the_request_carries_the_pinned_capture_binding` |
| **Absolute expiry mandatory** | `expires_at` is the claim's absolute `lease_expires_at_utc` (UTC, offset explicit) — never "N seconds from now" | same |
| **Expired capture rejects**, unknown capture rejects | Request creation happens under the job's live claim (`_assert_fence`): an expired lease cannot mint a request | `test_an_expired_capture_cannot_be_issued` |
| One durable capture id, one-time transition; duplicate identical capture returns no new output; changed identity under the same capture id conflicts | Capture identity is `capture:<job_id>` (server-owned, derived); the request identity is derived from it, so "the same capture with a different identity" is not expressible, and a repeat returns the existing row unchanged | `test_the_request_identity_is_stable_and_creation_is_one_time` |
| Resource scope from the job, never the payload | `record_camera_request` reads `scope_farm/scope_plot` **inside the same transaction** as the fenced insert; a payload claiming another farm cannot widen it | `test_the_request_scope_comes_from_the_job_not_the_payload` |
| Job identity, lease, retry ownership stay with G02 | The request is created under the claim's fence; retry/reclaim semantics are CP02's and unchanged | `test_a_capture_request_cannot_be_created_outside_its_claim` (CP02) |
| IF-P2-01: receipt is receipt-only, never implies inference | G02 produces **no receipt** for a camera occurrence at all; the request carries distinct `capture:`/`inference:` identities and `inference_state=NONE`. G02 never mints an image receipt. | `test_a_pending_request_is_not_an_effect_and_fabricates_nothing` |
| IF-P5/G01-01: P6 must not be the auth authority; G02 does not infer authorization from caller-controlled fields | The scope comes from the job row, the job's grant came from the accepted G01 authority, and the handler re-derives authority at the effect gate before the request is written | CP02/CP03 controls (`test_g02_s03_effects`, `test_g02_s03_api_scope`) |
| IF-P5/G01-01: **camera unavailability must not block irrigation or ventilation** | A blocked camera occurrence is isolated: in the same cycle the irrigation advisory completes normally | `test_an_unavailable_camera_does_not_block_irrigation` |
| IF-P5/G01-02: protected byte storage keyed by capture id + digest — P6/P5-owned, **not G02's** | Out of scope by owner, and stated as such: G02 never stores bytes, never exposes a path, and holds no retrieval API. | — (owner boundary, not a G02 claim) |

### Where the boundary is drawn, deliberately

* G02 **produces** the binding and the durable request. It does **not** consume captures,
  upload images, run inference, or write receipts — G03 is unstarted.
* `AGRISENSE_G03_CAMERA_CONSUMER` is still read, but only so a misconfiguration is **refused
  by name** rather than silently accepted. Nothing is imported from it.

---

## 3. P7 producer handoff — exact crosswalk

Version: `g02-p7-handoff/1`. Destination pin: P7 `dbad70eb…` (recorded in every event's
`provenance.p7_target`). Storage: this allocation's `g02_audit`, audit id `handoff:<event_id>`.

| Durable scheduler state | Event kind | Emitted why | Control |
|---|---|---|---|
| `blocked` (any refusal: sensor, tank, authority, consumer unavailable, handler absent) | `blocked_dependency` | the work stopped and a human/consumer should know | `test_a_blocked_outcome_is_offered_exactly_once` |
| `failed` (non-retryable / attempts exhausted) | `terminal_failure` | the work will not run again | `test_the_crosswalk_emits_only_for_terminal_or_uncertain_states` |
| `effect_state = EFFECT_OUTCOME_UNCERTAIN` | `outcome_uncertain` | an effect may have landed; never silently retried | same |
| recovery after an interrupted attempt | `recovery` | a restart reconciled work that was already underway | same (kind-level; the full recovery path is CP07's soak) |
| `completed` (effect committed) | **none** | success is not an alert | `test_the_crosswalk_emits_only_for_terminal_or_uncertain_states` |
| `retry_wait` / deferred | **none** | retryable and still being worked | covered by the same crosswalk test |

Each event carries: `handoff_version`, `event_id` = `dedup_identity`, `kind`, `source`
(job, family, schedule, occurrence key, attempt, fence, state, outcome code/detail, effect
state), `authority_scope` (farm, plot, resource, subject, mode), `provenance` (producer,
worker id, environment, policy, P7 target pin), `occurred_at_utc` (from the job's own
transition time) and `recorded_at_utc` (from the store's clock).

**Deliberately absent, and left `null` rather than invented:** `severity`, `recipients`,
`channel`, `delivered_at_utc`. Those are G04's to define under G04's authority. There is no
notification, no transport, no retry-to-a-recipient, and no delivery claim anywhere in this
checkpoint — `handoff.status()` reports `G04_CONSUMER_ADOPTION=PENDING_G04` and
`LIVE_NOTIFICATION_DELIVERY=NOT_AUTHORIZED`.

**Export / readback:** `handoff.export(store, path[, scope])` writes JSONL (`0600`, fsynced,
`consumer: PENDING_G04`); `handoff.readback(path)` re-verifies version and dedup identity and
refuses a stream whose version or identity was altered. Scoped retrieval:
`store.handoff_events(farm=…, plot=…)`.

---

## 4. A6 population moved by exactly one operation

The handoff writes durable state, so it is an authoritative open like any other and is
declared, not hidden:

| | S02 baseline | CP04 | CP05 |
|---|---|---|---|
| `A6.G02_PLAN` operations | 11 | 12 | **13** (`+ g02-scheduler-handoff`) |
| campaign opens (`G02_CAMPAIGN_OPENS`) | 13 | 15 | **17** |

The campaign exercises the new path as a real emission (stage `handoff`), so the declared
population and the observed opens are equal: `expected_operations == observed_operations ==
13`, `roots == observations == 17`, `failures == 0`, `population_conservation` true.
`g02-scheduler-handoff` is registered in the additive G02 plan with role `PARENT`.

---

## 5. Observed results

| Run | Result |
|---|---|
| `pytest tests/g02` | **128 passed, 2 skipped** (34.66 s) — `junit-g02-cp05.xml` |
| `pytest tests/g01` | **373 passed** (157.52 s) — `junit-g01-cp05.xml` |
| New CP05 module alone | 18 passed |
| S02 baselines (unchanged) | G02 83/81 passed + 2 gated skips; G01 373; F02-C 192; total 648 |

Delta from CP04 (110 → 128 passed) = 18 new controls, no test removed or weakened. Two S02
controls were *strengthened*, and this is stated plainly: the former
`test_a_configured_camera_consumer_turns_the_request_into_an_effect` asserted the fabrication
Central named (a module name ⇒ `issued` + receipt) and is now
`test_a_module_name_is_not_a_camera_consumer_and_cannot_mint_an_effect`, which asserts the
refusal instead. No product behaviour was relaxed to keep an old assertion green.

---

## 6. Residuals, stated honestly

1. **The P6 interface is proposed, not approved.** The scheduler conforms to the register as
   pinned; when Central adopts a different `CaptureBinding` field set, `resolve()` raises
   `P6_INTERFACE_FIELDS_CHANGED` and CP06/CP08 must re-pin. No silent fallback exists.
2. **G03 does not exist.** Every camera occurrence ends `blocked / pending_consumer`. This is
   the correct outcome, not a defect, and no image/receipt/inference is fabricated anywhere.
3. **P7/G04 adoption is pending.** G02 provides the producer half only; the event stream has
   no consumer in this milestone, and delivery is not authorized.
4. **Pin verification needs the Git object.** `resolve()` requires the pin to be present in
   the local object database. In a mirror that lacks it, the report says
   `verified: False` with the exact code — it never assumes the interface is fine.
5. **Recovery-kind emission is proven at the crosswalk level here.** The full
   interrupt-restart-then-recover path, including supervisor `SIGKILL`, is CP07's soak.
6. **The `enabled` route still 404s before scope admission** (CWE-639 enumeration) — carried
   from CP03, unchanged by this checkpoint; CP06 decides intentional-vs-admit-scope-first.
