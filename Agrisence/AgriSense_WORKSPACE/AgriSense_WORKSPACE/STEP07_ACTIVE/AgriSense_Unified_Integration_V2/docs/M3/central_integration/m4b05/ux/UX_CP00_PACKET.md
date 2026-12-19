# M4-B05-UX / UX-CP00 — contract inventory and bounded baseline correction

**Checkpoint:** UX-CP00 · **Branch:** `arena/92fe256e-agrisense` (see §13 on the branch-name
divergence) · **Directive:** General Central, M4-B05-UX (V8.1 adopted as Term-1 scope)

**Result:** one authorized executable correction (F-01, done and green), three investigations
returned with causal evidence (F-02, F-03, F-04), one new defect found by the required two-actor
review (F-05), and the inventory/design deliverables. No user-facing application was implemented;
no backend route, contract, model, threshold or pinned reference was changed.

> **Standing:** `GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`,
> `PHYSICAL_ENABLEMENT=FALSE`. Nothing here qualifies the V8.1 prototype, and nothing here is
> ordinary-user evidence: the owner's observations in §4 are **owner-reported local
> observations**, quoted as such, not Arena-executed tests.

---

## 1. Entry identity and protected-ref readback

| Item | Value |
|---|---|
| Branch (session) | `arena/92fe256e-agrisence` |
| HEAD | `db89eeb4c6c95b4fb5f3a6258a4d7b0db70a1211` |
| Tree | `a407c558ec0a015406fa074080eb839643a03dc2` |
| Parent | `1813af7bdb7eb7ffef6d477ea4b05bfd54532492` |
| Worktree at entry | clean (0 entries in `git status --short`) |
| Authorized remote `refs/heads/arena/92fe256e-agrisense` | `db89eeb4c6c95b4fb5f3a6258a4d7b0db70a1211` |
| Preserved remote `refs/heads/arena/92fe256e-agrisence` | `e36181b035ab33602974539bb6c0366771024109` |

Both were re-read from the remote at entry and at publication (§12). The three protected P6/P7
pins are unchanged: `P6_PIN=d14cd7a4b8fbd6537912ef7c57d79a3f92d53de1` (on
`parallel/p6-g03-camera-inference`), `P7_REF=dbad70eb21ea8e12644b78b600b69e34ee35cf97` (on
`parallel/p7-g04-alerts-notifications`), and both blobs verified by digest this checkpoint
(`evidence/m4b05/ux/ux_cp00_f03_cause_matrix.txt` §1).

---

## 2. Actual API and permissions inventory

Source of truth: `evidence/m4b05/ux/ux_cp00_route_inventory.tsv`, generated from the running
application by walking `iter_effective_routes(app.router)`.

| Measure | Value |
|---|---|
| Method+path pairs actually reachable | **90** |
| Unclassified (would be refused by the G01 enforcer) | **0** |
| Policy entries not bound to a reachable route | **0** |
| `PUBLIC_EXPLICIT` | 8 |
| `HUMAN_AUTHENTICATED` | 42 |
| `HUMAN_PERMISSION_ENFORCED` | 30 |
| `DEVICE_AUTHORITY` | 2 |
| `HUMAN_RESOURCE_SCOPED` | 5 |
| `TRUSTED_INTERNAL_ENFORCED` | 3 |

**A finding about the inventory method itself.** `len(app.routes)` — and therefore any inventory
built by iterating the app's top-level routes, and any documentation derived from it — reports
**79** and silently omits **13** routes, because current FastAPI stores `include_router` results
as lazy `_IncludedRouter` wrappers. All eleven capture/alert routes and
`POST /workflow/evaluate`, `POST /workflow/monitor` are among the missing thirteen. An inventory
built the naive way would have declared the whole camera and alert story unimplemented. This is
the same class of mistake G06-CP00 finding B6 recorded, and it is why the census here is
executable rather than transcribed.

The complete user-story-to-contract matrix is `UX_CP00_USER_STORY_MATRIX.md` (13 areas, 60 user
stories, each with endpoint, schema, owning service, auth class, real/partial/missing, the
smallest justified addition, and the positive/negative/cross-scope/degraded tests it requires).

---

## 3. Finding register

| Id | Class | Status |
|---|---|---|
| F-01 | Defect (frontend request construction) | **Corrected in this checkpoint** (§5) |
| F-02 | Contract gap (durable capture carries no crop identity) | Investigated; correction proposed (§6.1) |
| F-03 | Integration defect (one code for four causes) + environment cause | Investigated; cause proved, correction proposed (§6.2) |
| F-04 | Missing user interaction (climate cycle never requested) | Inventory + design (§6.3) |
| F-05 | **New** — capture identifier oracle, found by the required two-actor review | Investigated; correction proposed (§6.4) |
| C-01 | Correction to a prior record (an R1 claim is broader than its control) | Recorded (§6.5) |

---

## 4. The owner's observations, as given (not re-executed here)

Six synthetic readings accepted (HTTP 200, ready, five-minute cadence) · J1/J3/J4/J6 HTTP 200 ·
J2/J5 HTTP 422 `recommend_crop must not supply a selected crop` · direct tomato diagnosis
`Tomato___Late_blight` 0.999955 on `tomato-model-v1.0.0-integration` (development-only) · a stale
climate window correctly refused, a refreshed one completed · persistence forecast 24.5 °C ·
CatBoost temperature 24.396875546011096 °C, humidity 65.66930406689643 % · Rule 3 executed with
insufficient-data and provisional-profile limitations · no actuator execution · durable camera
requests created · an expired upload refused `CAPTURE_EXPIRED` · a valid upload produced
`rcpt-84fec5ead1d46a627ee318a9`, job
`infjob-b7c50e01f753e12d858579b3237a5940`, `ACTUAL_APPROVED_MODEL_EXECUTION`, label `Healthy`
62.6 % · alert sync/list HTTP 200 with **no alerts admitted**, two G02 handoff events skipped
`FACT_VOCABULARY_MISMATCH` · external delivery disabled.

Every one of those observations is consistent with what this checkpoint reproduces
independently, with one consequence the owner's own data makes visible and that §6.1 explains:
a label of **`Healthy` is a cucumber-vocabulary class**, not a tomato one.

---

## 5. F-01 — the authorized correction

**Defect.** `engineering_gui/src/domain/journeyPresets.js:buildJourneyRequest` attached the
operator's crop to every request (`if (crop) body.crop = crop;`), while the runner always supplies
one. The service refuses that pair by design — a recommendation carrying a chosen crop is a
foregone conclusion — so J2 and J5 could never succeed.

**Reproduced before the change** (`evidence/m4b05/ux/ux_cp00_f01_reproduction.txt` §1): both
recommendation bodies → `422 Value error, recommend_crop must not supply a selected crop`.

**Correction (the smallest one that removes the class, not the instance).**

```js
// engineering_gui/src/domain/journeyPresets.js
const body = { environment: preset.environment, scenario: preset.scenario };
// A recommendation journey must NOT carry a selected crop ...
if (preset.requiresCrop) body.crop = crop;
```

`requiresCrop` becomes the single source of the rule, so the builder cannot disagree with the
contract in either direction. One sentence was added to the runner's explanatory copy
(`live.js`): the crop control is used only by the journeys that require one. Nothing else in the
Studio changed.

**Evidence after the change** (same transcript):

| Journey | crop in request | HTTP | response `crop` |
|---|---|---|---|
| J1 open field · plant | yes | 200 | `"tomato"` |
| J2 open field · recommend | **no** | **200** | `null` |
| J3 open field · monitor | yes | 200 | `"tomato"` |
| J4 greenhouse · plant | yes | 200 | `"tomato"` |
| J5 greenhouse · recommend | **no** | **200** | `null` |
| J6 greenhouse · monitor | yes | 200 | `"tomato"` |

**Negative controls — nothing was weakened.**

* the backend still refuses a crop on `recommend_crop`: `422 recommend_crop must not supply a
  selected crop` (unchanged);
* the backend still requires a crop for `plant_selected_crop`/`monitor_existing_crop`:
  `422 A crop is required for the selected/monitoring scenarios`;
* the builder still refuses a missing required crop *before any request is made*, for all four
  requiring journeys;
* the recommendation response still carries `crop: null` and
  `no_final_crop_recommendation`, with `safety.actuator_execution_performed: false`.

**Tests.** `engineering_gui/tests/journeyPresets.test.mjs` gains three controls: the invariant
"the crop is attached when and only when `requiresCrop` is true" across all six presets; "a
recommendation journey never carries a selected crop, even when one is supplied" (both crops,
both recommendation presets); and "a crop-requiring journey still carries the selected crop"
(asserting there are exactly four). Suite: **208 passed, 0 failed, 0 skipped** (was 205).

---

## 6. F-02, F-03, F-04 and F-05 — causes, scope, proposed corrections

### 6.1 F-02 — the durable capture plane cannot express which crop it observed

**What the code says** (`evidence/m4b05/ux/ux_cp00_f02_crop_binding.txt`):

* the registry pins two active crops: `cucumber-model-v1.0.0` (6 classes, including `Healthy`)
  and `tomato-model-v1.0.0-integration` (10 `Tomato___*` classes);
* **G03's operational path has no crop input at all**: `services/g03/lifecycle.py:503` calls
  `load_approved_pin(self.repo_root)` and `:512` calls `ApprovedModelRuntime.open(self.repo_root)`,
  both defaulting to `crop="cucumber"`. The direct route `POST /api/v1/disease/predict` instead
  takes `crop_type` from the form and selects the model explicitly;
* the pinned P6 binding (`IF-G02-01`, pinned at `d14cd7a4`) has exactly five fields —
  `capture_id, resource_scope, job_id, lease_id, expires_at` — and the scope is
  `{farm, plot, resource}`. **No crop exists anywhere in the durable contract**, and the request
  row carries only `scope`, so an operator has no field in which to say "this is a tomato";
* the capture projection publishes `label`, `confidence`, `reason` — and **no model identity at
  all**; `model_version` exists only inside a *result's* provenance, so a degraded capture
  publishes nothing about which model it would have used;
* G04's adapter attributes the same capture to a *different* literal: `_allocation_scope` defaults
  `crop_id` to `"tomato"` while G03 executed cucumber. Two services, two defaults, one capture.

**Conclusion.** The owner's durable label `Healthy` is a cucumber class applied to a frame the
operator believed to be tomato. This is not a labelling bug in the response; it is the absence of
crop identity in the contract, plus two inconsistent defaults that hid it.

**Proposed correction (Central review required; not implemented).**

1. **Carry crop identity additively, outside the pinned binding.** Add an optional
   `crop_id` to the scheduler's own request contract (`g02-camera-request/1` → `/2`) and to the
   G03 receipt/job as a *sibling* of the binding, never inside `CAPTURE_BINDING_FIELDS`. The P6
   interface is pinned at `d14cd7a4` and must not be re-defined here.
2. **Fail closed.** Absent crop ⇒ refuse with `CAPTURE_CROP_UNKNOWN` (a named refusal), not a
   silent cucumber default. Unknown crop ⇒ `MODEL_NOT_APPROVED`. This preserves G03's existing
   honesty: no substituted model, no remapped classes, no promotion of a development-only model.
3. **Keep identity per operation.** `inference_job_id` already derives from `model_version`, so a
   different crop produces a different job id: existing receipts and jobs keep their identity and
   meaning, and no historical row is rewritten.
4. **Publish the pin.** The capture projection gains a `model` block — crop, version, weights
   digest, registry digest, `release_status` — whether the outcome is a label or
   `MODEL_RUNTIME_UNAVAILABLE`. A user must always be able to see which artifact was applied.
5. **One attribution, not two.** G04's `crop_id` must come from the same authority as G03's pin
   (the receipt's own `crop_id` once (1) exists), and stop defaulting to a literal.

Controls this correction must carry: two crops through the durable plane produce two pins and two
job ids; an absent crop refuses rather than selects; a receipt ingested before the change keeps
its original pin when re-read; a request whose crop has no registered model refuses by name; the
projection shows the same crop G03 executed, for both a successful and a degraded outcome.

### 6.2 F-03 — `FACT_VOCABULARY_MISMATCH`: four causes behind one code, and the one that fits

`evidence/m4b05/ux/ux_cp00_f03_cause_matrix.txt` records the whole trace.

* There is exactly **one** reporting site: `services/g04/lifecycle.py:150-160`, which wraps
  `p7_adoption.build_candidate(...)` in `except Exception` and reports
  `FACT_VOCABULARY_MISMATCH`.
* The pinned P7 objects are present and digest-matching **in this clone** (all four files,
  `matches_pin=True`), so the cause is not a corrupt pin here.
* Five controlled inputs, one real durable fact, five different underlying exceptions:
  `EvidenceError(source_state must be nonempty text)` ·
  `EvidenceError(source_record_id must be nonempty text)` ·
  `ScopeUnavailable(scope dimension 'crop_id' is missing or blank)` ·
  `EvidenceError(f02c.liveness state is outside the existing F02-C vocabulary)` ·
  `G04Refused(P7_REUSE_UNAVAILABLE: could not read the pinned P7 reference: fatal: not a tree object)`.
* **Reproduced end to end**: with the pinned P7 commit unavailable, the *same real event* that
  normally admits (`alr-1c4dcead66204f868abe`) is refused with
  `code=FACT_VOCABULARY_MISMATCH` and detail
  `the pinned P7 adapter rejected this fact for 'g02.handoff': P7_REUSE_UNAVAILABLE: could not
  read the pinned P7 reference: fatal: not a tree object`. Two such events produce exactly the
  owner's symptom: HTTP 200, two skips, zero admissions.
* **Why that cause is the likely one, and why it is environmental, not producer-side:** the P7
  pin lives on `refs/heads/parallel/p7-g04-alerts-notifications` and on **no other branch**, so a
  `--depth 1` or `--single-branch` clone of the arena branch does not contain the object. A
  current-version G02 event cannot carry a blank `state` or `job_id` (the writer refuses), and G04
  cannot produce a blank scope dimension (`AllocationScope` refuses first with
  `SCOPE_UNAVAILABLE`) — so a *bare* `FACT_VOCABULARY_MISMATCH` is not reachable from
  current-version producer evidence.
* **The genuine integration defect:** one `except Exception` collapses "your clone lacks a pinned
  commit", "the envelope is blank", "the scope is blank" and "the state is not in the vocabulary"
  into a single code. The platform reports an environment defect as a producer defect, and the
  operator's only recourse is to read prose inside a message.

**Discriminator for the owner (read-only, no allocation touched):**

```bash
cd <lane> && <venv>/bin/python -c "import sys;sys.path.insert(0,'.');\
from services.g04 import p7_adoption as p;\
[print(n, p.blob_facts(n)['sha256'][:16], p.blob_facts(n)['matches_pin']) for n in p.PINNED]"
```

Four readable lines with `matches_pin=True` ⇒ producer/mapping cause. Any
`P7_REUSE_UNAVAILABLE` ⇒ the clone lacks the pinned P7 commit.

**Proposed correction (Central review; not implemented).**

1. In `AlertLifecycle.admit`, re-raise a `G04Refused` unchanged instead of wrapping it, so
   `P7_REUSE_UNAVAILABLE` surfaces as itself.
2. Split the envelope failures from the vocabulary failure: `ScopeUnavailable` →
   `SCOPE_UNAVAILABLE`; `EvidenceError("… must be nonempty text")` → `FACT_IDENTITY_INCOMPLETE`;
   only a real vocabulary violation keeps `FACT_VOCABULARY_MISMATCH`.
3. Give the read boundary parity with G02's own reader: `facts.g02_handoff_events` should verify
   `handoff_version` and skip an unsupported version **by name**, exactly as
   `services/g02/handoff.py:readback` already does. Today G04's direct table read is the one reader
   without that guard.
4. The skip entry should carry the underlying exception's class, not only the code.

Controls: a pinned-object absence reports `P7_REUSE_UNAVAILABLE` (not a vocabulary code); a blank
identity reports `FACT_IDENTITY_INCOMPLETE`; a real `f02c.liveness` vocabulary violation still
reports `FACT_VOCABULARY_MISMATCH`; an unknown `handoff_version` is skipped by name and never
admitted; the positive case still admits exactly once (duplicate join, not a second alert).

### 6.3 F-04 — the climate cycle is never requested by the GUI

**Inventory of the actual contract.** There is no `/api/v1/climate/*` route. The cycle is a
*field* on the workflow request: `run_climate_cycle: bool` on `WorkflowRequest`
(`api/unified_workflow.py:121`), with three gates in the request validator —
it requires `environment == "greenhouse"`, `scenario == "monitor_existing_crop"`, and it is
executed at `unified_workflow.py:1385` only when the scope's buffer is ready. A missing or stale
window answers `200` with
`environment_monitoring: {status: "awaiting_six_cadenced_readings", received: n, …}`, and the
service itself tells the caller what to do:
`"Submit 6 valid five-minute readings using /api/v1/readings before requesting run_climate_cycle"`.
The readiness and freshness rules live in `DataBuffer.is_ready()`
(`api/app.py:398`), consulted at `:2310`, `:2467` and `:1397` — the app must **read** them, never
re-implement the 600-second window or the six-reading cadence.

**The defect.** `renderJourneyRunner` calls `ctx.actions.evaluate(journey.id, …)`, i.e.
`POST /api/v1/workflow/evaluate`, and `buildJourneyRequest` sets `run_climate_cycle` only when
`inputs.runClimateCycle === true` — which no caller ever supplies. J6 therefore runs monitoring
without a cycle, and the owner's successful cycle came from outside the GUI.

**Design (proposed; not implemented).** A user-facing "request a climate prediction" action on the
plot workspace, separate from the journey list:

1. It first reads readiness (`POST /workflow/monitor` with `run_climate_cycle: false` or the
   evaluate equivalent) and renders `status`/`received` verbatim.
2. It offers the cycle only when the window is ready, with the window's own age shown against the
   service's bound.
3. It sends `run_climate_cycle: true` with `climate_context` built from the plot's **declared**
   inputs; measured, forecast and synthetic values are separate, labelled fields — the UI never
   promotes one into another.
4. It requests no actuation; the response's `safety` block is rendered on the result.
5. A stale/insufficient window renders the service's own refusal and the exact next step, and
   *does not* offer a retry that would silently re-submit readings.

### 6.4 F-05 — the capture plane answers 403 where an absent id answers 404 (new)

Found by the required two-actor review (`evidence/m4b05/ux/ux_cp00_scope_oracle_review.txt`), with
two isolated authorized actors in a disposable `0700` allocation:

| Question | Actor A (owner, farm-a/plot-1) | Actor B (operator, farm-b/plot-9) |
|---|---|---|
| `GET /captures/requests` | 200, one request | **403** `an explicit farm scope is required; the default scope is not available to a farm-scoped principal` |
| `GET /captures/{A's capture}` | 200 | **403** `the caller is not a member of the requested farm/plot scope` |
| `GET /captures/capture:job-does-not-exist` | — | **404** `CAPTURE_UNKNOWN` |
| `POST /captures/{A's capture}/inference` | — | **403** (same text) |
| `GET /alerts/{A's alert}` vs an absent alert id | 200 | **404** `ALERT_UNKNOWN` in both cases — identical |
| `POST /alerts/sync {farm: farm-a}` | — | **403** |

So the alert plane masks existence correctly, and **the capture plane does not**: a 403 tells the
caller that the id exists and belongs to a farm they are not a member of. `capture_status` and
`run_capture_inference` look the receipt up (404 if absent), then call `admit_scope` with the
*record's* scope, which raises 403 for a non-member. The asymmetry is two lines of ordering.

**Proposed correction (a four-line change plus one control; not implemented because CP00 authorizes
only F-01):** in both handlers, when the scope admission fails for a scope derived from the record,
answer exactly what an absent id answers — `404 CAPTURE_UNKNOWN` — and keep 403 only for a scope
the *caller* supplied and may not use. Then add the two-actor parity control to `tests/r1`, the one
the suite currently does not have (C-01).

### 6.5 C-01 — a correction to the R1 record

`M4_B05_S01_R1_RECORD.md` §3/§6 and the docstring of `tests/r1/test_r1_capture_alert_http.py` say
"a record outside the caller's scope answers exactly like a record that does not exist". That is
true for **alerts** (asserted, and re-verified here) and **not true for captures** (F-05). The R1
suite never asserted the capture half. The claim is corrected here; the historical record and the
commit it describes are left untouched, as the directive requires.

---

## 7. UX architecture, visual direction and screen map

`UX_CP00_ARCHITECTURE.md`. Summary: an independent `user_web/` application (React 18.3.1 +
TypeScript 5.6.3 + Vite 5.4.11, pinned, nothing installed), "Field Notebook" visual direction,
true RTL/LTR and light/dark, print-first bilingual documents, and **one** narrowly justified
boundary — a same-origin session BFF that holds the user's token server-side and the adapter
secret only for the three synthetic-input routes. If Central refuses that boundary, the
consequence is stated plainly: no Simulation Lab in the user application.

---

## 8. Dependency and implementation-path proposal

`UX_CP00_ARCHITECTURE.md` §2 and §6: 11 direct runtime dependencies with exact versions, the
forbidden list (raw JSON, stack traces, engineering endpoints, fixture fallback), and the six
finite checkpoints. No `package.json`, lockfile or `node_modules` was created in CP00 — a pinned
version in a table is not the same as a verified install, and claiming otherwise would be exactly
the kind of evidence this programme refuses.

---

## 9. UX-CP01 … UX-CP06

| CP | Contents | Depends on |
|---|---|---|
| CP01 | Shell, tokens, i18n + RTL, error/unavailable primitives, the session boundary (or its explicit absence), Areas 1 & 4 schemas, F-05 parity control with two browser sessions | the §4 boundary decision |
| CP02 | Areas 4 & 5 complete; F-01 as a UI-layer regression control (J2/J5 cannot carry a crop from the client) | CP01 |
| CP03 | Areas 3, 6, 7, 9 — with Area 3.4 either implemented (if authorized) or an explicit "history unavailable: no read route" panel | CP01; a decision on the readings read route |
| CP04 | Areas 8 & 10 | F-02, F-05 and F-03 resolved |
| CP05 | Areas 11 & 12 | the §4 boundary decision |
| CP06 | Arabic/English pass, a11y pass, degraded-state matrix, two-actor controls, release packet | CP02–CP05 |

---

## 10. Obligations register

**Local (owner runtime).** Confirm the P7 pin is present (§6.2 discriminator) · install
`libgl1`/`libglib2.0-0` so the approved runtime imports (§`OWNER_LOCAL_VERIFICATION_R1.md` §1.3) ·
do not rebuild the recovered P1 runtime · preserve `data/agrisense_state.sqlite3`
(`sha256 3bd8b718…`, unchanged this checkpoint).

**Backend decisions required before CP02+.** (1) readings read route (Area 3.4); (2) device list
(Area 2.5); (3) report endpoint or client-composed reports (Area 12); (4) the session BFF;
(5) F-02 crop identity contract; (6) F-03 code split; (7) F-05 oracle fix.

**Final release (unchanged, not advanced by CP00).** `GATE_SW_ACCEPTED`, `GATE_FULL_ACCEPTED`,
`TERM1_ACCEPTED`, `PHYSICAL_ENABLEMENT` all remain FALSE · `FRQ-SOAK-1..4` remain open · the
approved models remain `development_only` · no cloud, no hardware, no actuation, no delivery.

---

## 11. Changed files

| File | Change |
|---|---|
| `engineering_gui/src/domain/journeyPresets.js` | F-01: crop attached only when `requiresCrop`; comment records why |
| `engineering_gui/src/live.js` | one sentence of runner copy: the crop is used only by journeys that require one |
| `engineering_gui/tests/journeyPresets.test.mjs` | +3 controls (invariant, both recommendation presets, both crops, the four requiring journeys) |
| `docs/M3/central_integration/m4b05/ux/UX_CP00_PACKET.md` | this packet |
| `docs/M3/central_integration/m4b05/ux/UX_CP00_USER_STORY_MATRIX.md` | 13 areas / 60 user stories |
| `docs/M3/central_integration/m4b05/ux/UX_CP00_ARCHITECTURE.md` | stack, visual direction, screen map, CP01–CP06 |
| `docs/M3/central_integration/evidence/m4b05/ux/ux_cp00_route_inventory.tsv` | 90-row census with policy class, reason, handler |
| `docs/M3/central_integration/evidence/m4b05/ux/ux_cp00_f01_reproduction.txt` | pre-fix 422, post-fix 200×6, three negative controls |
| `docs/M3/central_integration/evidence/m4b05/ux/ux_cp00_f02_crop_binding.txt` | pins, binding fields, projection, two defaults |
| `docs/M3/central_integration/evidence/m4b05/ux/ux_cp00_f03_cause_matrix.txt` | five exceptions, the wrap, the discriminator |
| `docs/M3/central_integration/evidence/m4b05/ux/ux_cp00_scope_oracle_review.txt` | two-actor review (F-05) |

No file under `api/`, `services/`, `agrisense/`, `tests/` (Python) or `data/` was modified.

---

## 12. Tests, commands, failures, and publication

**Run on this checkpoint's tree** (before the commit below):

| Command | Result |
|---|---|
| `node --test tests/*.test.mjs` (in `engineering_gui`) | **208 passed, 0 failed, 0 skipped** |
| `python -m pytest tests/r1 -q` | **27 passed** |
| `python -m pytest tests/r1 tests/g01/test_route_coverage.py tests/g02/test_g02_s02_api.py tests/g04 -q` | **157 passed** |
| `python -m pytest tests/r1 tests/g02 -q` | **191 passed, 6 skipped** (the 6 skips are pre-existing in `tests/g02`) |
| route census (`iter_effective_routes`) | 90 / 0 unclassified / 0 unbound |

**Known, pre-existing and not caused by this checkpoint:** `tests/g03` keeps the 13 failures that
are identical at `e36181b0` (the approved runtime cannot import without `libGL.so.1`);
`tests/test_f02_b4_ingest.py::test_repository_database_is_never_created_by_ingress` fails only
because the preserved database exists in this workspace (41/41 in a clean checkout);
`tests/test_api_crop_routing.py` fails **only** when run in the same session as
`tests/test_api_smoke.py` and `tests/test_api_controller_routing.py`, identically at
`e36181b0` (verified in a worktree of the base commit).

### 12.1 Identities and publication

| Item | Value |
|---|---|
| CP00 commit | `8b01ce6e3dc85c7a3ebb4411706e9be2813206f5` |
| CP00 tree | `1c171f652cabd3b18bccfbaf6eec0969d460a6cd` |
| Parent | `db89eeb4c6c95b4fb5f3a6258a4d7b0db70a1211` (the accepted entry) |
| Browser qualification on that commit | **25 passed** (studio `127.0.0.1:45759`, backend `127.0.0.1:45713`, allocation `/tmp/ux-cp00/state/allocation`, Chromium 131, Playwright 1.49.1) |
| Published as | fast-forward of `refs/heads/arena/92fe256e-agrisense` only, by explicit refspec, dry-run first |
| Preserved | `refs/heads/arena/92fe256e-agrisence` remains `e36181b035ab33602974539bb6c0366771024109`, untouched and re-read after the push |
| Force push / merge / reset / deploy | **none** |

---

## 13. Branch identity, and how publication is isolated

Central's entry gate requires the authorized ref `arena/92fe256e-agrisense`; the session's local
branch is `arena/92fe256e-agrisence` (one letter apart — `agrisence` vs `agrisense`). The platform
fixes the session's branch name, so switching or renaming it is not available to this session; the
substance of the requirement is nevertheless satisfied and was verified:

* the local branch is at exactly the accepted commit and tree (`db89eeb4` / `a407c558`), and the
  authorized remote ref is at the same commit;
* publication is confined to the authorized ref by an **explicit refspec**
  (`git push origin HEAD:refs/heads/arena/92fe256e-agrisense`), never a bare `git push`, never
  `--all`, `--mirror` or a force flag;
* the session branch has **no upstream configured** (`push.default` unset, `branch.*.remote`
  absent), so a bare `git push` fails rather than publishing anywhere;
* the hazard was measured, not assumed: `git push --dry-run --all origin` *would* fast-forward
  `arena/92fe256e-agrisence` from `e36181b0` to the new head. That command is therefore excluded
  for the rest of this session, and both remote refs are re-read after every push (§12.1).

If a future checkpoint must run on the literal ref name, it needs an environment that can rename
the session branch; that is a platform change, not a repository one.

### 12.2 Post-push readback

Observed immediately after publishing `9a2b067e` (fast-forward from `db89eeb4`, explicit
refspec, no force):

```text
e36181b035ab33602974539bb6c0366771024109	refs/heads/arena/92fe256e-agrisence   ← preserved, unmoved
9a2b067ed12c7bf1b968fd13881b8ffdfe48157f	refs/heads/arena/92fe256e-agrisense   ← authorized, advanced
```

The authorized ref therefore carries, in order: `db89eeb4` (accepted entry) → `8b01ce6e` (CP00
code and documents, tree `1c171f652cabd3b18bccfbaf6eec0969d460a6cd`) → `9a2b067e` (§12.1). This
paragraph is itself part of the publication commit that follows `9a2b067e`; that commit's identity
is reported in the checkpoint's return message rather than inside its own file.
