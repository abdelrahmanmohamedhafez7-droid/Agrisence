# GC-G02-S03-R2 — the four boundary corrections

**Status:** candidate ready for final Central acceptance. **Entry head:** `6ea326ed` (the R1
readback commit; the R1 packet and its publication readback are unchanged history).
**Change class:** boundary-only correction. No new service role, no second projection
implementation, no schema migration, no new lane, no deployment. G03 and G04 remain
unstarted.

Central accepted R1 and disclosed, as bounded unavailable capabilities, the sensor-profile
limitations (humidity / soil moisture / weather-safety authority are not fabricated and are
not reopened here). What follows is only the common protected-effect boundary: the four
places where an effect could still be written by something other than the claim that was
authorized for it.

---

## 1. Actual monitoring scope

**Finding.** `project_once_on_lease()` evaluates every simulation node in its environment and
takes no scope argument, yet the boundary checked only the declared job scope, and
`Authorization` had no authoritative scope at all. A farm-only membership could therefore
authorize an effect that reached the whole allocation.

**Correction (smallest safe kind).**

* `services/g01/identity.py` declares the allocation-wide membership explicitly:
  `ALLOCATION_WIDE_SCOPE = "*"`, `allocation_wide_role(memberships)` and
  `holds_allocation_wide(memberships, permission)`. Only a membership whose farm is `*` (and
  whose plot is empty or `*`) counts; a farm-only membership is **never** widened, whatever
  its role is called.
* `services/g02/authz.py` owns the single effect-scope declaration
  (`EFFECT_SCOPE_CLASS = {"monitoring.projection": "allocation_wide"}`,
  `DEFAULT_EFFECT_SCOPE_CLASS = "farm_scoped"`, `effect_scope_class(family)`) and gives
  `Authorization` an authoritative `scope` field. `authorize()` step 5b refuses
  `ALLOCATION_SCOPE_NOT_HELD` unless the permission is held at allocation scope whenever the
  family's effect class is allocation-wide **or** the occurrence names no farm. A decision
  taken at allocation scope may act on a farm (`decided_at: allocation_wide`); the reverse is
  never allowed.
* `services/g02/effects.py` imports that declaration (no second table) and refuses
  `SCOPE_CLASS_MISMATCH` when the decision's class is narrower than the effect's class, even
  when the occurrence names a farm.

**Control.** Two farms provisioned independently in one allocation authority, a real
farm-scoped principal enrolled on each, and a real F02 store: both occurrences are refused and
**no projection effect exists** (no receipt, no cycle row, no F02 store is even created). The
pair to that refusal is a real allocation-wide principal running the same occurrence: the
projection commits (`EFFECT_COMMITTED`), one `completed` cycle row exists, and the receipt
names `f02c_projection`.

## 2. Originating claim correspondence

**Finding.** `_SealedProjectionRequest` carried the environment and the cycle identity but not
the claim that enqueued it; the owner thread recomputed the seal from whatever row was
current, so a request could be answered with a window belonging to a different claim.

**Correction.**

* `_SealedProjectionRequest(…, claim=None)` now validates a whitelisted bundle
  (`job_id, attempt_no, fence, lease_owner, seal, occurrence_key, payload_digest, scope`), keeps
  the lease token private, and exposes `.claim` / `.claim_digest()`.
* `SchedulerComposition` builds that bundle with one implementation
  (`gateway_composition.claim_bundle(claim, cycle_id)`) and submits it with
  `ProjectionGuard(..., require_claim=True)`; a request without a claim is refused
  `ORIGINATING_CLAIM_ABSENT`, and the request's cycle identity must name the bundle's job.
* `EffectBoundary(..., expect_claim=…)` compares the originating bundle with durable scheduler
  state after dequeue — seal, job, attempt, fence, lease owner, occurrence, scope
  (farm/plot/resource) and payload digest — and refuses `ORIGINATING_CLAIM_MISMATCH` on any
  difference. Nothing is re-derived from the current row.

**Controls.** A request with the **current cycle identity and a wrong originating seal** is
refused with `ORIGINATING_CLAIM_MISMATCH`, the job stays `leased`, and the F02 store holds
**zero** cycle rows. The unmodified claim projects exactly once. A claim-less request is
refused by the operational guard. The lease token appears in no request `repr`, no
`request.claim`, and no boundary report; the reported seal is the claim seal.

## 3. No unguarded operational entry

**Finding.** `services/g02/__main__.py` built a `Worker` without `guard_required=True`, so the
standalone entry could call `evaluate_once()` outside the guarded owner-thread boundary.

**Correction.** The standalone entry now composes `Worker(..., guard_required=True)` and
provides no seam for a synthetic submitter or reader. A monitoring occurrence is refused by
name (`PROJECTION_GUARD_ABSENT`) instead of being projected unguarded; a deployment that wants
monitoring runs the supervised gateway, which owns the executor.

**Controls (the actual CLI, `python -m services.g02`).** With a due monitoring schedule and a
camera job: exit 0, `blocked=2`, `completed=0`; the monitoring job is `blocked`
`PROJECTION_GUARD_ABSENT`, **no F02 store exists** in the allocation afterwards; the camera
request *is* created (pending) under the protected window, which shows the entry did not simply
stop doing protected work. `--sensor-reader`, `--projection-submitter`, `--authority` and
`--policy` are rejected as unrecognized arguments: test-owned seams cannot be injected into
operational configuration.

## 4. Camera pending-request mutation

**Finding.** Pending-request creation is a durable protected mutation — it records the
allocation's intent to capture — but it was written outside the validated window, so a
revocation could land between the authority check and the insert.

**Correction.** `SchedulerStore.record_camera_request(..., connection=None)` shares one
implementation (`_record_camera_on`: fence assertion, server-derived scope read, insert,
read-back) between the standalone path and the protected path. `handlers.camera_capture`
creates the request inside `context.effect_boundary(job)` — the same window as any other
protected effect (seal/attempt/fence revalidated, G01 writer exclusion held) — and commits it
there via `EffectBoundary.commit()` before the window releases. Under `guard_required` a
missing boundary is refused `EFFECT_GATE_ABSENT` rather than degrading.

**Controls.** A revocation from another process cannot commit while the window holds the
authority store (`database is locked`), the request commits inside the window, and the
revocation commits after it; a revocation committed *before* the request refuses it and leaves
no row. Pending semantics are unchanged: `pending_consumer`, `image_state=NONE`,
`inference_state=NONE`, `delivery=NOT_AUTHORIZED`, `g03_started=False`, no receipt, and
reconciliation consumes nothing.

---

## R1 controls: one disclosed fixture correction

`tests/g02/test_g02_s03_r1_ordering.py` was corrected to describe the corrected contract:
monitoring controls enqueue under **allocation-wide** authority, and the controls that need a
farm-scoped principal use a farm-scoped family. The R1 **evidence packet** (`../s03-r1/`, 15
files) is untouched — see `R1_CONSERVATION.txt`. The R1 numbers below are historical and are
not relabelled as newly executed.

## Targeted native operational control (no soak repeat)

`tests/g02/test_g02_s03_r2_native.py` runs the real supervised gateway
(`start_gateway` → contained child → `iot.f04_supervised_gateway.run`) against a real Mosquitto
broker over mutual TLS, with the composition enabled by the trusted deployment configuration.
While authenticated telemetry is being delivered: the allocation-wide scheduled occurrence
projects on the gateway's owner thread (`EFFECT_COMMITTED`, receipt `f02c_projection`), an
occurrence enqueued under a real farm-scoped operator enrolled in the same authority is
refused (`ALLOCATION_SCOPE_NOT_HELD`) with no cycle row and no receipt, delivery continues
afterwards, and the gateway shuts down cleanly (exit 0). The five-minute soak was **not**
re-run; it stays R1 historical evidence.

## Bounded requalification (newly executed for R2)

| lane | selection | collected | passed | skipped | failed | junit |
|---|---|---|---|---|---|---|
| G | `tests/g02` (incl. 14 R2 controls) | 170 | 166 | 4 | 0 | `junit-g02-native.xml` |
| A | `tests/g01` + `tests/test_f03_admitted_ledger_binding.py` | 380 | 380 | 0 | 0 | `junit-g01-native.xml` |
| B | F02 boundary/ingest/session selections (12 modules) | 231 | 231 | 0 | 0 | `junit-f02-native.xml` |
| C | F04 gateway, connected authority, D44 supervised, D50, D52 | 41 | 41 | 0 | 0 | `junit-f04-native.xml` |
| F | F02-C / API / domain-rule selections (13 modules) | 392 | 392 | 0 | 0 | `junit-f02c-api-domain.xml` |
| | **total** | **1,214** | **1,210** | **4** | **0** | |

Disclosed transient: the first execution of lane C produced one failure in
`test_d52_confirmed_history_and_nonzero_f02_wal_checkpoint` (`tel_count 0 == 1`, a broker/WAL
timing assertion taken after a hard kill). The log is preserved verbatim as
`lane-c-first-attempt.log.txt`; the lane passes on re-execution (41/41) and the failing test passes
in isolation. No G02 source is on that path.

Environment unchanged: `measure_fingerprint.py` over `/home/user/p1s17-runtime` and
`/home/user/p1s17-broker` gives `2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860`,
73,340 entries — identical to R1 (`fingerprint-after.json`).

**Historical, retained and separately reported (not newly executed):** R1 lanes G/A/B/C/D/E/F
1,223 passed + 4 skipped, R1 soak 1 passed in 329.59 s, A06 the literal 10-test S17-R2
selection 10/10 — all under `../s03-r1/`.

## Scope discipline

* No invented service role; allocation-wide authority is a real G01 membership (`*`).
* One projection implementation: the executor's owner thread. One effect-scope declaration:
  `authz.EFFECT_SCOPE_CLASS`. One camera-request writer: `_record_camera_on`.
* No lease credential in any public report.
* No merge, no force push, no deployment, no physical actuation, no new parallel lane.

## Return block

```
G02_ACTUAL_MONITORING_SCOPE_ENFORCED=TRUE
G02_ORIGINATING_SEALED_CLAIM_CORRESPONDENCE=TRUE
G02_STANDALONE_GUARD_BYPASS_REFUSED=TRUE
G02_CAMERA_REQUEST_AUTHORITY_ORDERING=TRUE
G02_TARGETED_NATIVE_RESULT=PASS (real broker, supervised gateway, live delivery; allocation-wide occurrence projected, farm-scoped occurrence refused, 0 unauthorized effects)
R1_EVIDENCE_CONSERVED=TRUE (15 files, empty diff, blob ids recorded in R1_CONSERVATION.txt)
FINAL_PUBLISHED_HEAD=SEE_PUBLICATION_READBACK
FINAL_PUBLISHED_TREE=SEE_PUBLICATION_READBACK
PUBLICATION_VERIFIED=SEE_PUBLICATION_READBACK
G02_CANDIDATE_READY_FOR_FINAL_CENTRAL_ACCEPTANCE=TRUE
```
