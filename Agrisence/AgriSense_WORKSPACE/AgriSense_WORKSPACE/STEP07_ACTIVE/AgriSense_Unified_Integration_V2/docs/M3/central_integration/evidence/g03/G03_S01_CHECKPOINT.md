# GC-G03-S01 — bounded camera-lifecycle checkpoint (CP01)

**Status:** `G03_S01_CP01_COMPLETE_PENDING_CENTRAL_REVIEW`
**Lane:** integrated arena lane `arena/92fe256e-agrisense`, continuing the authorized G03 scope.
**Boundary:** first bounded slice of GC-G03-S01. Not G04. Not deployment. No hardware. No merge.
**Contract version:** `g03-camera-lifecycle/1.0`
**Evidence tier:** `DURABLE_UPLOAD_RECEIPT` — a stored image and a durable receipt, nothing more.
`physical_capture_claimed = false`, `approved_model_executed = false`, `diagnosis_confirmed = false`.

This packet records what was built, what was executed to prove it, and exactly where the claims stop.
Every number below is re-derivable from the artifacts in this directory.

---

## 1. Pinned P6 source and manifest audit — before any adoption

Central required the exact P6 source and manifest to be audited first. The audit
(`services/g03/p6_audit.py`, record `P6_AUDIT.json`, controls
`tests/g03/test_g03_s01_p6_audit.py`, 10/10 green) reads the pinned Git **objects**, never a
working copy or a branch:

| Check | Result |
|---|---|
| Pin is the commit G02 already relies on (`P6_PIN`) | `d14cd7a4b8fbd6537912ef7c57d79a3f92d53de1` — identical |
| `p6_camera_lifecycle.py` vs P6's published SHA-256 | `d71a9611…e843c505` — match, 56,573 bytes |
| `p6_cp04_events.py` vs P6's published SHA-256 | `82617f4d…46e6d429` — match, 19,932 bytes |
| Published identity rows parsed from P6's own handoff | 10 |
| Interface register declares `IF-G02-01` with the five binding fields | yes |
| Register marks its interfaces `PROPOSED` / `NONDEPLOYABLE` | yes (G03 reads them as proposals only) |
| `HANDOFF_MANIFEST.json` present at the pin | yes, 1,004,515 bytes |
| Handoff disclaims integrated G03 acceptance / physical capture | yes, both |
| Handoff's declared source checkpoint `6c2a2f08…` | object **absent** from this clone — recorded as absent, not assumed; the pin carries byte-identical sources |
| Verdict (computed from the findings) | `P6_AUDIT_CLEAN` |

G03 therefore adopts P6's *published interface shape and evidence vocabulary*, and nothing else:
no P6 code is imported, no P6 acceptance is inherited, no P6 proposal is promoted to a contract.

---

## 2. What G03 owns, and what it deliberately does not

G02 records a durable camera request — five-field `CaptureBinding`, scope, expiry, and an explicit
"nothing downstream happened" detail block (`image_state=NONE`, `inference_state=NONE`,
`delivery=NOT_AUTHORIZED`) — then stops. G03 is the consumer that may turn such a request into a
stored image, a durable receipt and an inference job.

Three authorities stay separated, because collapsing them is how this class of system fabricates
evidence:

| Authority | Owner | G03's relation |
|---|---|---|
| **authority** | G01 sessions/memberships | re-derived at G03 **execution** time, never trusted from the request |
| **admission** | G02 durable camera request + binding | read read-only (`mode=ro`); G03 never writes the scheduler store, never promotes a request |
| **evidence** | G03 protected byte store, receipts, inference results | written inside transactions that revalidate admission first |

Deliberately **not** done: no controller replacement, no second scheduler, no fabricated image, no
fabricated inference output, no invented hardware capability, no event delivery, no retention
deletion, no actuation, no G02 write of any kind.

---

## 3. Module map

| Module | Responsibility |
|---|---|
| `services/g03/constants.py` | every declared version, identity field, state, operation and refusal code; binding fields **imported** from `services.g02.camera_contract` |
| `services/g03/errors.py` | `G03Refused` (a decided refusal with a code) and `G03Unavailable` (an honest incapacity with a code) |
| `services/g03/g02_source.py` | the read-only view of the G02 scheduler store; opens `mode=ro`, declares `OP_G02_REQUEST_READ` |
| `services/g03/admission.py` | `admit()` — durable request + binding + scope/expiry correspondence + execution-time G01 authority; `TrustedClock` refuses caller-supplied or naive times |
| `services/g03/jpeg.py` | structural JPEG validation before anything is stored: signature, EOI, decode, 15 MiB cap, 20 MP cap, 96 px minimum side |
| `services/g03/bytes_store.py` | protected object store: `0700` root, `0600` files, symlink/escape refusal, `objects/<farm>/<plot>/<sha[:2]>/<sha>.jpg` |
| `services/g03/store.py` | `g03.sqlite3`: captures, receipts, receipt conflicts, inference jobs, attempts, results — each write transactional with an in-transaction revalidation |
| `services/g03/model.py` | the approved-model registry pin (`cucumber-model-v1.0.0`), re-verified from `model_registry.json`; `open()` raises `G03Unavailable MODEL_RUNTIME_UNAVAILABLE` when `torch`/`ultralytics` are absent |
| `services/g03/lifecycle.py` | `CameraLifecycle.open/ingest/run_inference/drain/status/reconcile`; separate capture and inference identities; exactly one terminal result per job; synthetic predictors cannot publish |
| `services/g03/census.py` | A6 operation census and the computed `runtime_identity()` |
| `services/g03/p6_audit.py` | the pinned P6 source/manifest audit (§1) |
| `services/g03/qualification.py` | the A6 native qualification runner (§7) |
| `scripts/g03/run_a06_qualification.py` | CLI for the qualification run |
| `scripts/g03/build_evidence_packet.py` | CLI producing `P6_AUDIT.json` and `SUBJECT_MANIFEST.json` |

---

## 4. The contract, in one page

* **Capture identity** — `capture_id` is the G02 request's own identity (`capture:job-…`); G03 does
  not mint a second capture identity. The five binding fields (`capture_id`, `resource_scope`,
  `job_id`, `lease_id`, `expires_at`) must be complete, must match the durable row, and must match
  the identity G03 was asked to admit.
* **Receipt identity policy** — `g03-receipt-identity/1.0` over 12 fields, RFC 8785 canonicalised,
  `identity_digest` recorded; one policy decides idempotency for the pre-check, the write
  transaction, a retry's returned receipt and the inference handoff, so two callers cannot disagree
  about whether two uploads are "the same".
* **Receipt id** — `rcpt-` + `sha256(identity)[:24]`.
* **Inference identity** — deliberately *separate*: `infjob-` + `sha256(rfc8785({job_protocol_version:
  g03-inference-job/1.0, receipt_id, capture_id, scope, receipt_identity_policy,
  receipt_identity_digest, model_version}))[:32]`.
* **States** — `PENDING`, `CLAIMED_OR_RUNNING`, `RETRY_PENDING`, `SUCCEEDED`, `INCONCLUSIVE`,
  `UNAVAILABLE_OR_DEGRADED`, `TERMINAL_FAILURE`. Terminal states are exactly `SUCCEEDED`,
  `INCONCLUSIVE`, `TERMINAL_FAILURE`; a retryable outcome clears the lease and never completes.
* **Status DTO** — `{pending, available, inconclusive, failed, unavailable}`, always with a reason
  and `diagnosis_confirmed: false`.
* **Execution class** — `ACTUAL_APPROVED_MODEL_EXECUTION` or `SYNTHETIC_FIXTURE_CONTROL`; a
  synthetic result is refused publication (`SYNTHETIC_RESULT_NOT_PUBLISHABLE`) whenever the caller
  asks for an actual prediction (the default).
* **Refusal codes** — 39 named codes, one per failed correspondence, so a control can assert the
  *reason* and not merely that something failed.

---

## 5. Controls: every deliverable has a control that fails without it

| # | Deliverable | Control(s) | Suite |
|---|---|---|---|
| 1 | P6 audit before adoption | 10 controls incl. digest match, proposal-only status, absent checkpoint reported | `p6_audit` |
| 2 | Integration with the **existing** G02 request interface | request must be `pending_consumer`; nothing is promoted; binding read from the durable row | `admission`, `system` |
| 3 | Authoritative capture identity + five-field binding | incomplete binding, mismatched binding, mismatched identity, scope mismatch, expiry, absent expiry | `admission` |
| 4 | Durable admission + integrity | empty/oversize/not-JPEG/truncated/oversize-pixel/min-side refusals; decode before store | `admission`, `evidence` |
| 5 | Replay and idempotency | identical re-upload → same `rcpt-`, `idempotent=true`; different bytes → `CAPTURE_CONFLICT` + durable conflict row | `evidence` |
| 6 | Separate capture and inference identities | job id derived from receipt identity; distinct from `capture_id`; stable across replays | `inference` |
| 7 | Execution-time authorization and revocation | revocation between admission and commit → `AUTHORITY_REVOKED`, transaction rolled back, no capture/receipt row | `system` |
| 8 | Genuine inference only via an approved model | registry pin re-verified; absent runtime → `MODEL_RUNTIME_UNAVAILABLE`; synthetic → refused | `inference` |
| 9 | Honest degraded states | `UNAVAILABLE_OR_DEGRADED` + reason; no label, no confidence, `diagnosis_confirmed=false` | `inference`, `system` |
| 10 | Crash recovery and reconciliation | process killed after object write → orphan reported, `receipts=0`; expired lease → `RETRY_PENDING`, no result invented; deleted object → `STORED_BYTES_MISSING`; symlink escape refused | `system`, `evidence` |
| 11 | A6 operation census | every store operation declared; undeclared open refused; census `CENSUS_CLEAN` | `system`, `census` |
| 12 | A6 native qualification | `A06_NATIVE_QUALIFIED`, 78/78 (§7) | `qualification` record |
| 13 | G02 preservation | scheduler-store digest unchanged across ingest+drain; `G03_STARTED=False`; `consumer_state()=UNAVAILABLE`; `image_state/inference_state=NONE`; `delivery=NOT_AUTHORIZED`; store contract suite 17/17 | `system`, `g02_store_contract` |

Causal controls are paired: each refusal has a positive counterpart that must succeed (e.g. the
rollback control is followed by the same path committing when no revocation occurs; the conflict
control is followed by the idempotent path returning the same receipt).

---

## 6. Executed results

| Suite | Tests | Failures | Errors | Skipped | JUnit SHA-256 |
|---|---:|---:|---:|---:|---|
| `g03_cp01_admission` | 14 | 0 | 0 | 0 | `3d9b3018c057b79b…` |
| `g03_cp01_evidence` | 14 | 0 | 0 | 0 | `7d40f1a5328bc572…` |
| `g03_cp01_inference` | 14 | 0 | 0 | 0 | `dafb19dae790b277…` |
| `g03_cp01_system` | 9 | 0 | 0 | 0 | `050539977328d20a…` |
| `g03_cp01_p6_audit` | 10 | 0 | 0 | 0 | `4c54d054a856ec82…` |
| `g02_store_contract` (preservation) | 17 | 0 | 0 | 0 | `863410e4a18f2262…` |
| **Total** | **78** | **0** | **0** | **0** | record `A06_NATIVE_QUALIFICATION.json` |

Observed end-to-end, in the qualification run itself (real G02 allocation, real G01 principal, real
JPEG bytes, real SQLite):

```
capture_id      capture:job-ef351e7b1b892dfa6f43d5aa
receipt_id      rcpt-557fe7b9314ff116d10d35e4
inference_job   infjob-16bd85d115297db33c60ed1730ebf562
object          objects/farm-a/plot-1/77/77a639…eb12.jpg
drain           UNAVAILABLE_OR_DEGRADED
status          unavailable / MODEL_OR_DEPENDENCY_UNAVAILABLE
reconcile       1 object, 1 receipt, 0 orphans, 0 missing, 0 corrupt, 0 results
```

The approved cucumber model's registry pin resolves (`cucumber-model-v1.0.0`,
`release_status=development_only_external_validation_pending`) but `runtime_available=false`
(`torch`, `ultralytics` absent). The operational path therefore ends in an honest degradation — not
a label, not a confidence, not a diagnosis.

---

## 7. A6 native qualification

`A06_NATIVE_QUALIFIED` — `A06_NATIVE_QUALIFICATION.json`, produced by
`scripts/g03/run_a06_qualification.py` with strict findings (a run with any finding exits non-zero
and writes `A06_NATIVE_FINDINGS`).

Native facts recorded, not asserted:

| Field | Value |
|---|---|
| Host | `e2b.local`, Linux `6.1.158+`, x86_64, 2 CPUs |
| Interpreter | CPython 3.11.2, SQLite 3.40.1 |
| Declared pins | `pytest 9.2.0`, `rfc8785 0.1.4` (`requirements-contract-tests.txt`) |
| Decoder | Pillow 13.0.0 |
| Model runtime | `torch: null`, `ultralytics: null` ⇒ `approved_model_executable=false` |
| Registry digest | `293a96280fc05aacbd3383640ad7ff40878654a10c75a8c222a1ef42f6b2bab8` |
| Runtime identity digest | `ee024157c10c0ef1b115e5a6ae7ce1a9d29dba98a611c00505cb3c0bee7dd0f5` |
| Census | 34 observed operations, 6 declared, 0 undeclared — `CENSUS_CLEAN` |
| Censused paths | `g02_scheduler.sqlite3` (read-only), `g03.sqlite3`, protected object root, one object |
| Host clock at run | `2026-12-19T07:42:35Z` → `07:42:48Z` (recorded verbatim as the host reported it) |
| Record SHA-256 | `cc52e28e5c2471f424ebeac9d02efaaf5f091f67aa571f819da4eb43c6302861` |

The census paths matter as much as the counts: the only G02 file the run touched is the scheduler
database, and it was opened `mode=ro`.

---

## 8. Where the claims stop (read this before accepting)

1. **No approved-model execution.** Every inference outcome in this checkpoint is
   `UNAVAILABLE_OR_DEGRADED / MODEL_OR_DEPENDENCY_UNAVAILABLE`. The model runtime is absent by fact,
   and nothing here was relabelled to look like a prediction. A later slice must run the approved
   model where `torch`/`ultralytics` exist.
2. **No physical capture.** G03 accepts bytes it is given; it does not operate a camera, and it says
   so (`physical_capture_claimed=false`, evidence tier `DURABLE_UPLOAD_RECEIPT`).
3. **G02's accepted suites are not re-run here.** The archived P1 runtime that hosted the accepted
   1,210-test campaign is gone; this runtime cannot dispatch G02's handler path, which imports
   `services/g01/api_scope.py` and therefore `fastapi`. Observed verbatim:
   `HANDLER_ERROR:ModuleNotFoundError`. Re-running the accepted campaign in a foreign runtime would
   be a *new* campaign, which the G03 boundary forbids. G02 preservation is instead asserted by
   `g02_store_contract` (17/17) and by the in-process controls in §5 row 13. The gap is recorded in
   `A06_NATIVE_QUALIFICATION.json` under `unavailable_g02_suites`, not omitted.
4. **No event, no retention, no actuation.** G03 emits no event, deletes nothing under retention
   policy, and actuates nothing. P6's own proposals remain non-emitted and non-delivered.
5. **`CENSUS_CLEAN` is a census of this run's operations**, computed from observations the store
   reported, plus a static check that only `store.py` and `g02_source.py` open connections. It is
   not a claim about code paths that never executed.

---

## 9. Open items for the G03 continuation

See `OPEN_ITEMS.md`. In short: approved-model execution where the runtime exists; G02 suite
re-verification in a runtime that can host it (or an explicit Central decision to leave it to the
archived campaign); the live-sensor and delivery obligations that belong to later G03 slices; and
whatever Central requires before the G03 acceptance boundary.

---

## 10. Artifacts in this directory

| File | Contents |
|---|---|
| `G03_S01_CHECKPOINT.md` | this packet |
| `P6_AUDIT.json` | the computed P6 audit (§1) |
| `A06_NATIVE_QUALIFICATION.json` | the native qualification record (§7) |
| `SUBJECT_MANIFEST.json` | SHA-256 + Git blob of all 21 subject files and the contract-test pins |
| `junit/*.xml` | one JUnit XML per suite, hashed in the record |
| `OPEN_ITEMS.md` | what remains, stated as obligations rather than wishes |
