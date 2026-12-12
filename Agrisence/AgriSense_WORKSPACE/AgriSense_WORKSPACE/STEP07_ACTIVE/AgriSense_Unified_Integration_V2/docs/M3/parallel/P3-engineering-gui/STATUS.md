# P3-01 — Engineering GUI & Simulator Studio: Discovery Status

| Field | Value |
|---|---|
| Checkpoint | `P3-01-R1_DISCOVERY_CORRECTIONS` (revision of `P3-01_DISCOVERY_AND_CAPABILITY_MATRIX`) |
| Assignment | Assignment 01 — P3-01 Discovery and Capability Matrix |
| Lane | P3 — Engineering GUI & Simulator Studio (independent of Flutter and firmware) |
| Final disposition | **`P3_01_DISCOVERY_PUBLISHED_PENDING_INDEPENDENT_REVIEW`** |
| `lane_accepted` | **false** |
| `project_accepted` | **false** |
| `production_ready` | **false** |
| `physical_commissioning_performed` | **false** |
| Subject commit (immutable base) | `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` |
| Revision subject (published predecessor) | `2be24d273bd4b9d7448af9357d1fd4e32e80ca46` (tree `2fe14fcdce566b2361c51bf4eea60ead7f72a292`) |
| Revision parent | `78ff42d61735cc273b88fedd315f5336bb045d4d` |
| Immutable base parent | `a3ee12cd525292a9c8678ed53597bb0321155aba` |
| Subject tree | `2857740bc8733b6db5336f855138c854a476c451` |
| Publication target | `refs/heads/parallel/p3-engineering-gui` (fast-forward only) |
| A4 reference | `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` (read-only; not merged) |
| Date | 2026-12-12 (revision R1) |

## 1. What this checkpoint is

P3-01 is the **discovery and capability-matrix** deliverable for Assignment 01.
It records what the repository actually contains at the pinned base, reconciles
that state against the master plans and against the frozen A4 prototype, and
produces a testable contract for the future Engineering GUI and Simulator
Studio. It does **not** implement the GUI, does **not** create a simulator, and
does **not** claim acceptance of any kind.

The deliverable is entirely documentation and machine-readable data under one
exclusive root:

```
docs/M3/parallel/P3-engineering-gui/
```

relative to `ACTIVE_BACKEND_ROOT`.

## 2. Headline findings

1. **The backend is real but unverified in this environment.** The canonical
   FastAPI application exposes 57 route registrations, a six-journey workflow
   router, a simulated pump state machine, a simulated ventilation state
   machine, and an irrigation persistence layer. None of it could be imported or
   executed here because `fastapi`, `pydantic`, `uvicorn`, `httpx`, and
   `pytest` are not installed (limitation L-01). Every backend capability is
   therefore recorded as `IMPLEMENTED_NOT_VERIFIED` or `BLOCKED`, never as
   verified.
2. **The simulator already exists, in-process, and is safe by construction.**
   `services/pump_simulation.py` and `services/vent_simulation.py` are pure
   state machines that require a literal double opt-in and never touch hardware.
   The GUI's simulator mode should reuse them rather than reimplement them.
3. **Camera capture is not implementable today.** `capture_status` is an accepted
   F01 up kind but is excluded from `INBOUND_DELIVERY_KINDS`; there is no F02
   capture path; no durable receipt exists. The F04 blocker is recorded, not
   bypassed (`P3-G-01`…`P3-G-03` are `BLOCKED`).
4. **The 15-channel vocabulary is not a REST contract.** It lives in the F04
   simulator. Four conversions are explicitly refused: CO2 ppm from raw ADC,
   PPFD from lux, litres from pulses, and tank percentage from two floats. The
   GUI must preserve those refusals rather than reintroduce the conversions as
   display conveniences.
5. **A4 is a presentation shell, not an integration.** Its 12 views, defensive
   DOM handling, and conformance harness are worth reusing; its fixture bundle,
   absence of network I/O, and absence of inference are not. Reuse is selective
   (see `A4_PROTOTYPE_REUSE_ASSESSMENT.md` §6).
6. **Several real gaps exist that no amount of GUI work can close**: no incident
   store (G04), no durable event timeline, no export route, no reset route, no
   locale support, and no authentication/tenant model. These are recorded as
   `BLOCKED` with named prerequisites rather than papered over.

## 3. Deliverable inventory

| File | Purpose |
|---|---|
| `STATUS.md` | This human-readable status and disposition. |
| `STATUS.json` | Machine-readable status, dispositions and gate results. |
| `HANDOFF_MANIFEST.json` | Byte-level inventory of every immutable artefact in this root. |
| `CHANGELOG.md` | Chronological record of checkpoint changes. |
| `RECOVERY.md` | Exact recovery procedures for shallow-clone, object-resolution, and scratch-contamination failures. |
| `P3_01_DISCOVERY_REPORT.md` | Narrative discovery report: repository state, reconciliation, capability classification, channel and journey analysis. |
| `SOURCE_PROVENANCE.json` | Per-source blob identity, SHA-256 and byte count. |
| `A4_PROTOTYPE_REUSE_ASSESSMENT.md` | Selective reuse assessment of the A4 prototype. |
| `FEATURE_CONTRACT_MATRIX.json` | 99 feature records across nine functional areas, with six-value status vocabulary. |
| `SCENARIO_TEST_MATRIX.md` | 39 planned scenarios (S01–S39), none executed here. |
| `P3_ARCHITECTURE_PROPOSAL.md` | Design proposal for a future implementation; not an implementation. |
| `READ_ONLY_ADAPTER_ALLOWLIST.json` | Proposed allowlist for a future read-only adapter; introduces no endpoint. |
| `evidence/P3-01/01_ENTRY_IDENTITY.md` | Entry identity, worktree state, ancestry, dependency objects. |
| `evidence/P3-01/02_REMOTE_INVENTORY.md` | 29-head remote inventory at entry and before publication. |
| `evidence/P3-01/03_SOURCE_VERIFICATION.md` | Route inventory, source hashes, and per-source verification results. |
| `evidence/P3-01/04_TOOLCHAIN.md` | Measured toolchain and environment facts. |
| `evidence/P3-01/05_FOCUSED_VALIDATION.md` | Exact commands, exit codes and observed output. |
| `evidence/P3-01/06_SCOPE_VERIFICATION.md` | Proof of exclusive path scope and non-touch of shared sources. |
| `evidence/P3-01/07_KNOWN_LIMITATIONS.md` | Limitations, blockers, and observed documentation inconsistencies. |
| `evidence/P3-01-R1/INDEPENDENT_REVIEW_CORRECTIONS.md` | Review findings and the correction applied to each. |
| `evidence/P3-01-R1/VALIDATION_RESULTS.json` | Machine-readable output of the R1 structural validator. |
| `evidence/P3-01-R1/validate_p3_01_r1.py` | The R1 structural validator and its execution instructions. |

## 4. Capability classification summary

The six permitted values are defined in `FEATURE_CONTRACT_MATRIX.json`. Counts
across the 99 records:

| Status | Count | Meaning in this checkpoint |
|---|---|---|
| `IMPLEMENTED_NOT_VERIFIED` | 66 | Present in committed source at the pinned commit; not executed here. |
| `BLOCKED` | 17 | A named prerequisite or protected-contract change prevents implementation. |
| `SIMULATION_ONLY` | 15 | Exists only inside a simulator or synthetic fixture; no physical path. |
| `NOT_APPLICABLE` | 1 | Deliberately out of scope for this release. |
| `IMPLEMENTED_VERIFIED` | 0 | Nothing was executed and observed end-to-end in this environment. |
| `PROPOSED_MOCK_ONLY` | 0 | No feature was promoted on a mock alone. |

The 15 `SIMULATION_ONLY` records are exactly the 15 F04 channels
(`P3-B-01`…`P3-B-15`). The absence of `IMPLEMENTED_VERIFIED` is a statement about
this environment, not a defect finding: no backend runtime was available.

## 5. Safety posture

The following invariants were treated as non-negotiable throughout discovery and
are carried into the contract matrix:

* **Missing data never becomes zero.** A missing channel stays absent; it is
  never zero-filled.
* **No derived physical quantity without a calibration.** CO2 ppm is not derived
  from `raw_adc`; PPFD is not derived from lux; litres are not derived from
  uncalibrated pulses; tank percentage is not derived from two floats.
* **ACK is not confirmation.** An acknowledged command is not a delivered
  volume; a `capture_status` heartbeat is not image capture.
* **Independent failures are never aggregated into a combined success.** Window
  A failing while Window B succeeds is reported as two outcomes, never as
  "ventilation OK".
* **A non-image buffer is never presented as an image.** The F04 synthetic buffer
  is explicitly not JPEG.
* **No real actuation.** Nothing in this checkpoint issues, simulates through a
  real actuator, or authorizes a physical command.

## 6. Explicit non-claims

* No backend route was added, removed, or modified.
* No database was opened for write; no broker was launched; no device was
  addressed.
* No A4 file was merged, cherry-picked, or copied into the delivery root.
* No `engineering_gui/` directory was created; it remains the future
  implementation root.
* No test was executed against the canonical backend; the 563-check and 81-check
  results belong to the A4 conformance suite, run against a scratch extraction
  of the immutable A4 commit.
* No claim is made that MOD-01…MOD-12 modularity, G05 component-lifecycle
  acceptance, or G06 six-journey acceptance is satisfied or partially satisfied.

## 7. Review status

This checkpoint is **published for independent review**, not accepted. The
disposition `P3_01_DISCOVERY_PUBLISHED_PENDING_INDEPENDENT_REVIEW` means:

* the artefacts are complete against the Assignment 01 deliverable list;
* the evidence is traceable to named commits and hashes;
* an external reviewer has not yet adjudicated the capability classifications,
  the A4 reuse decisions, or the architecture proposal.

A review of this checkpoint was subsequently received. It accepted the
publication integrity, scope, provenance and historical evidence, and
conditionally accepted the content: five targeted corrections were required.
They are applied in §8 and published as revision R1 (§10.3). Conditional
acceptance is not acceptance: the disposition above remains unchanged, and
`lane_accepted` and `project_accepted` remain `false`.

`lane_accepted`, `project_accepted`, `production_ready`, and
`physical_commissioning_performed` are all **false** and must remain false until
an authorized acceptance process changes them.

## 8. Revision R1 — corrections applied

Independent review accepted the discovery package's publication integrity,
scope, provenance and historical evidence, and conditionally accepted its
content. Five targeted corrections were required. They are applied here without
repeating discovery or re-running the A4 campaign. The revision's gate results
are recorded in `STATUS.json` (`r1_gates`): corrections complete, applicable
focused checks passing, publication readback passing, and zero out-of-scope
changes. The readback gate refers to the published revision, not to this
section.

### R1-C01 — Strict read-only semantics

The architecture proposal previously described the read-only view as GET-only
while also admitting `POST /api/v1/readings` and listing
`POST /api/v1/rules/5/evaluate`. Both statements were wrong. The proposal now
states that `READ_ONLY_BACKEND` accepts only allowlisted, source-reviewed `GET`
operations; no `POST`, `PUT`, `PATCH` or `DELETE` is eligible, including
advisory evaluation, inference and synthetic ingestion. Transport
admissibility is separated from scientific classification and from
persistence behaviour. Synthetic ingestion is reassigned to the simulator /
mock profile, where its in-memory write is explicitly labelled.

### R1-C02 — Feature classification reconciliation

Six records were observed with `POST` methods (or no route at all) while
carrying `read_only_safe=true`. A new field,
`read_only_backend_eligible`, now states transport eligibility explicitly and
is `false` for every non-GET record and every record without a concrete
verified route. `read_only_safe` was separately re-reviewed: it is now `false`
for the GET routes whose handlers write or lazily initialise state
(`/api/v1/models/crops` and the three `/api/v1/pump-simulation/*` reads), because
lazy timeout reconciliation persists a transition inside a `GET`. Those routes
are recorded as `excluded_read_only_candidate` and appear in the allowlist's
`excluded_routes` with the observed mechanism.

### R1-C03 — Authorization and isolation

The backend has no accepted G01 tenant/ownership model, and `farm`/`plot` are
partition keys rather than authorization. The proposal now forbids production
or owner-data connectivity, public deployment, device connectivity, credential
entry into the browser bundle, arbitrary remote hosts, and access to real
farm/plot operational data. Optional backend access is restricted to an
explicitly configured private loopback test backend with synthetic data and an
isolated store; the default profile is MOCK. A test that imports `api.app` must
set `AGRISENSE_DB_PATH` to a dedicated temporary path before import.

### R1-C04 — Coordination schema

`STATUS.json` now exposes the review's required coordination fields
(`lane`, `checkpoint`, `base_sha`, `subject_sha`, `status`, `lane_accepted`,
`project_accepted`, `completed`, `remaining`, `dependency_pins`,
`test_results`, `blockers`, `next_action`, `general_central_review_required`,
`owner_action_required`). `subject_sha` names the prior published commit, not
the future containing commit. STATUS.md, STATUS.json, RECOVERY.md and
CHANGELOG.md now agree on the entry identity, completed gates, remaining gates,
limitations and next action.

### R1-C05 — Design ambiguities

The documented disagreements (soil EC units, humidity units, raw-ADC
interpretation, physical versus logical sensor identity, profile versus
trained-model availability, camera capture-status admission, and the G03/G04/G05
future contracts) are preserved rather than resolved by invention. No conversion
is introduced for CO₂, PPFD, litres, tank percentage or physical position, and
the timeline discussion states explicitly that no complete authoritative event
ledger exists; the interim view may only present labelled operation records.

## 9. Revision publication

R1 is published as additional commits on the same branch, after the accepted
content commit, by normal fast-forward only. The revision commits change
documents and machine-readable records inside this root; they add no backend
route, no database write, and no device interaction.

## 10. Publication readback

The checkpoint was published to `refs/heads/parallel/p3-engineering-gui` by a
single fast-forward push from `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` to
`260abc8fd3b4961e8e4580c26a83c7205e7d1341`:

* **Publication commit:** `260abc8fd3b4961e8e4580c26a83c7205e7d1341`
* **Published tree:** `8b51a318737d20b6f932d2d80019bfbd26163155`
* **Push range:** `ad0ee98d..260abc8f` (linear, one commit, no merge commit,
  no force-push)
* **Readback command:** `git ls-remote --heads origin`
* **Readback result (immediately after the content push):** 29 heads, identical
  to the entry inventory except for the target ref itself; `main` (`d80f903…`)
  and `arena/b7904c38-agrisence` (`d62fd831…`) unchanged; no tags.

### 10.1 A later readback observed an external ref addition

A subsequent full inventory, taken after the metadata commits, returned **30
heads**. One ref was present that was not in the entry inventory:

```
ad0ee98dfd76346f7e0e341b0558d8a023cf08d3  refs/heads/parallel/p2-flutter-handoff
```

That ref points at the **entry commit**, not at any commit produced here, and
was not created, pushed, or written by this checkpoint; only
`refs/heads/parallel/p3-engineering-gui` was written. It is recorded here
because an unexplained head-count change would otherwise look like an anomaly
in this checkpoint's own history. Its shape is consistent with a sibling lane publishing a handoff ref against
the same shared base, but this checkpoint makes no claim about who created it
or why. The per-ref comparison
remains the authoritative check; a bare head count is not.

### 10.2 Follow-up metadata commits

The readback above was written into this document *after* the publication
commit, which necessarily requires a further commit. That follow-up is
metadata-only: it records the readback and changes no evidence, classification,
or contract. Its own SHA is deliberately not embedded in itself, for the
self-reference reason stated in `02_REMOTE_INVENTORY.md` §4. Readers who need a
single immutable reference should cite `260abc8f…` as the content-bearing
publication commit and treat the tip of `parallel/p3-engineering-gui` as the
current location of this document.


### 10.3 Revision R1 readback

The correction revision was published to the same branch by a normal
fast-forward push, after the accepted content commit:

* **Revision commit:** `4d8bfc850f33ca751b5b6f274c862b324ee854a6`
* **Revision tree:** `998004e2476e413b19981471c6ff3ed6be37ab28`
* **Revision parent:** `2be24d273bd4b9d7448af9357d1fd4e32e80ca46` (the accepted
  discovery publication; not the immutable base `ad0ee98d`)
* **Push range:** `2be24d27..4d8bfc85` (linear, one commit, no merge commit,
  no force-push, no tag)
* **Readback command:** `git ls-remote --heads origin refs/heads/parallel/p3-engineering-gui`
* **Readback result:** `4d8bfc850f33ca751b5b6f274c862b324ee854a6`
* **Remote tree comparison:** `refs/remotes/origin/verify-p3^{tree}` equals
  local `HEAD^{tree}` (`998004e2…`), so the pushed tree is byte-identical to the
  verified local tree.
* **Manifest re-verification from the remote commit:** all 21 entries recomputed
  from `git cat-file blob` at the published revision — 0 size mismatches and 0
  SHA-256 mismatches.
* **Validator:** `python3 evidence/P3-01-R1/validate_p3_01_r1.py` → exit 0,
  31/31 checks passed; `evidence/P3-01-R1/VALIDATION_RESULTS.json` records the
  same result. These are structural checks, not runtime verification.
* **Worktree:** clean after the push; no staged or unstaged file remains.

The readback statements above were written into a metadata-only follow-up
commit on this branch; that commit changes no evidence file and does not alter
the revision commit identity recorded here.
