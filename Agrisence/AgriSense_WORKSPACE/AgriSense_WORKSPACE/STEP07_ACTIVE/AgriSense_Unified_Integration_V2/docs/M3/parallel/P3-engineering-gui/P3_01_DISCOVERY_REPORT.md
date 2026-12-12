# P3-01 Discovery Report

**Checkpoint:** `P3-01_DISCOVERY_AND_CAPABILITY_MATRIX`
**Subject commit:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`
**Immutable base parent:** `a3ee12cd525292a9c8678ed53597bb0321155aba`
**Date:** 2026-12-12
**Disposition:** `P3_01_DISCOVERY_PUBLISHED_PENDING_INDEPENDENT_REVIEW`

---

## 1. Purpose, scope and non-goals

Assignment 01 asks for a discovery of actual repository state, a reconciliation
of that state against the governing plans and the frozen A4 prototype, a
capability classification, a six-journey and fifteen-channel feature contract,
a scenario test matrix, an architecture feasibility assessment, a scoped
reuse assessment of A4, and a durable, reviewable checkpoint.

This report delivers those findings. It is written to be read by someone who
will later decide whether to build the GUI, so it separates three things that a
status report often conflates:

* **what exists** (source-level facts, with hashes),
* **what can be exercised** (runtime facts, with the environment that prevented
  exercise),
* **what is proposed** (design judgments that are explicitly not decisions).

**Non-goals.** This checkpoint does not implement the GUI, does not create a
simulator application, does not add or modify a backend route, does not touch
shared backend API, database, IoT, rules, or CI configuration, does not merge or
cherry-pick A4, and does not claim final acceptance. `engineering_gui/` — the
future implementation root — was deliberately not created.

## 2. Method and evidence standard

Every factual statement in this report is traceable to one of four evidence
classes:

1. **Committed source** at the pinned commit, identified by Git blob identifier
   and SHA-256 (`SOURCE_PROVENANCE.json`).
2. **Historical evidence documents** already in the repository (F01–F05 and
   F04 CP02/CP03 records), cited by path and treated as *other checkpoints'*
   results — never re-labelled, never re-run, never upgraded.
3. **Executed checks** performed in this session, recorded with exact command,
   exit code, and observed output (`05_FOCUSED_VALIDATION.md`).
4. **Explicit inference**, labelled as such, and confined to design judgments.

A capability was not promoted on the basis of a filename, a documentation
claim, a test count, or the mere presence of a route. That rule is what keeps
the classification honest: a route that exists in source but could not be
imported is `IMPLEMENTED_NOT_VERIFIED`, not `IMPLEMENTED_VERIFIED`.

## 3. Repository identity and baseline

The authenticated remote is
`https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git`. The working
branch is `arena/596f9a6f-agrisence`; the designated publication target is
`refs/heads/parallel/p3-engineering-gui`. At entry both resolved to the same
commit, `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, whose tree is
`2857740bc8733b6db5336f855138c854a476c451` and whose parent is
`a3ee12cd525292a9c8678ed53597bb0321155aba`. The working tree was clean
(`git status --porcelain` empty; 4,705 tracked paths).

The checkout was shallow at entry. `HEAD^` was initially unresolvable; one
`git fetch --deepen=1 origin` supplied the missing parent object. This is a
recovery action, not a change to history: the repository remains shallow, no
commit was rewritten, and `git merge-base --is-ancestor` confirms the working
HEAD descends from the pinned base.

The remote held 29 heads and no tags. The designated target matched HEAD
exactly, so publication could only be a fast-forward. Two protected references
were observed unchanged: `main` at `d80f903…` and the General Central branch
`arena/b7904c38-agrisence` at `d62fd831…`. The A4 handoff ref
(`arena/ab4efc72-agrisence`) resolved to `40ed0c3f…`; the A7 certified-final ref
resolved to `e6238be9…` and was deliberately not consumed.

The full inventory, including the two same-SHA sibling refs
(`parallel/p1-runtime-recovery` and `parallel/p4-embedded-handoff`, both pinned
to the entry commit), is recorded in `evidence/P3-01/02_REMOTE_INVENTORY.md`.

## 4. Source reconciliation against the governing plans

### 4.1 V3 (frozen baseline)

`AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md` (blob `758b1026…`, SHA-256
`46d4a1d4…`, 45,135 bytes) is preserved byte-for-byte. Its rule numbering
(R1–R5), its six-journey framing, and its acceptance-gate naming (G01…G06) are
the vocabulary used throughout this checkpoint. Nothing in V3 was edited, and
this checkpoint does not reinterpret its gates.

### 4.2 V4 (companion planning document)

`AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` (blob
`dd0b05dd8c8dafb9057603d67d5ed5d7bf791ae3`, SHA-256 `61d2ec02…`, 71,112
bytes) matches `V4_EXPECTED_BLOB` exactly. V4 is the direct authority for the
GUI requirement set: §7.3 enumerates the ten properties a future Engineering
GUI must preserve (separate read-only view and isolated simulator, J1–J6
presets, synthetic inputs, optional real inference, version diagnostics, command
timeline, camera/fault/reconnect tests, simulation-only reset, evidence export,
and no shadow calculations or real actuation). §4.2.5 keeps MOD-01…MOD-12 as the
mandatory modularity acceptance matrix; this checkpoint references that matrix
but does not claim it.

V4 also leaves four decisions open that directly constrain P3:

* **D2** — SQLite is approved for isolated simulation; PostgreSQL remains a
  candidate pending an owner decision. This matters because a simulator that
  persisted its state would force a storage decision the plan has not made.
* **D3** — MQTT publisher principal propagation and provisioning are unresolved,
  with no insecure fallback permitted. Any GUI view that claims to show "who
  published" would overstate what the system knows.
* **D7** — GUI location and framework are undecided; a lightweight web client
  is a candidate, and the Flutter team owns its source. This checkpoint therefore
  describes a web-shaped architecture without mandating a framework.
* **D11** — `M3-B-RUNTIME-EXCEPTION-001` remains open; a clean-host verification
  is not satisfied by a local preflight. Nothing here closes it.

### 4.3 Hardware inventory

`OWNER_HARDWARE_INVENTORY_V2.json` (blob `fcd4ba23…`, SHA-256 `8c6f3c2c…`,
27,324 bytes) declares `status: RECORDED_NOT_COMMISSIONED` and
`evidence_classification: DOCUMENTATION_ONLY_NO_HARDWARE_VERIFICATION`. It is
a documentation-only bill of materials: 36 components (`HW-611`…`HW-636`) plus
10 unconfirmed engineering additions (`ADD-01`…`ADD-10`). It establishes no
installed hardware, no calibration, and no measured unit. Any statement in this
checkpoint that refers to "the sensor" refers to a *documented component*, not
to a verified device.

### 4.4 Observed reconciliation gaps

Reconciliation surfaced six concrete inconsistencies. They do not invalidate
the discovery, but they must be resolved before an implementation checkpoint
depends on them:

| ID | Inconsistency | Consequence |
|---|---|---|
| I-01 | `soil_ec` is `mS/cm` in the F04 simulator and `µS/cm` in the hardware inventory; the V4 measurement table expresses EC as `µS/cm /1000 = dS/m`. | A GUI that displays "EC" without a unit conversion note would silently change the number's meaning. |
| I-02 | `humidity` is `%` in the simulator and `%RH` in the model contract (`Rhair`). | Cosmetic in most contexts, but `%` alone is ambiguous between relative humidity and something else. |
| I-03 | `raw_adc` is typed `int` with no documented bit depth or reference voltage. | Any conversion from ADC counts would be unsupported; none is offered. |
| I-04 | The REST sensor registry exposes 7 logical sources and 10 model features; the F04 simulator exposes 15 physical channels. There is no validated adapter between the two vocabularies. | The GUI cannot present a single "sensor list" without choosing one vocabulary and labelling the other. |
| I-05 | V3 states a crop catalogue of 18 open-field plus 9 greenhouse crops; the profile file holds 20 entries (18 active, 2 archived). | The numbers are reconcilable only if the two archived cereals are excluded; the catalogue size should be stated with its exclusion rule. |
| I-06 | `config/crop_models.json` configures 2 climate-model crops while 20 crop profiles exist. | "Eligible" and "model-available" are separate axes; a single green check would misrepresent one of them. |

## 5. Backend capability inventory

### 5.1 Route surface

The canonical application (`api/app.py`, 2,743 lines, SHA-256 `8fb3ad2c…`)
declares 51 routes. The workflow router (`api/unified_workflow.py`, 1,499 lines,
SHA-256 `21f036b9…`) adds two under `/api/v1/workflow`. Four disease routes are
appended by path from `agrisense/api.py` (`e9c80844…`), giving **57
registrations** in total. The complete method/path/handler table is in
`evidence/P3-01/03_SOURCE_VERIFICATION.md` §4.

Three structural facts about that surface matter for a GUI:

1. **There is no general read API for events.** Operations can be listed and
   read (`/pump-simulation/operations`, `/vent-simulation/operations`), but there
   is no chronological cross-source event feed. A timeline panel would have to be
   either a projection of operation records (explicitly partial) or a backend
   addition.
2. **Privileged writes are concentrated and gated.** `PUT /api/v1/irrigation/state`
   and `POST /api/v1/irrigation/confirmed-dose` require a trusted-adapter token
   and fail closed with 403 without it. Registry mutation routes
   (`PUT|DELETE …/models/crops/{crop_id}`, `…/sensors/registry/{sensor_id}`,
   `…/profiles/crops/{crop_id}`) exist but are guarded by a dependency gate.
3. **The health payload is honest.** `GET /api/v1/health` returns
   `actuation_enabled: false` and `esp32_connected: false`; the legacy
   `/health` route explicitly does not certify inference. A GUI that renders a
   green "system healthy" pill from this payload alone would be reading
   liveness as readiness.

### 5.2 Persistence

`services/persistence.py` defines `GreenhouseStore(db_path, timezone=None)`.
Its constructor creates the parent directory and calls `_initialize()`, which
connects with `sqlite3.connect(..., timeout=10)`, enables `PRAGMA foreign_keys`,
sets `busy_timeout=10000`, `synchronous=FULL`, and `journal_mode=WAL`, then
creates `light_samples`, `irrigation_states`, and `irrigation_events`.

Two consequences follow directly:

* **Constructing a store is a side effect.** Importing a module that constructs
  one creates or opens a database file.
* **`api/app.py` constructs a process-wide store at module import** (line 421,
  `store = GreenhouseStore(_db_path, timezone=_irrigation_tz)`). Importing the
  application therefore touches the default database unless `_db_path` is
  redirected.

This is exactly the class of behaviour a simulator must not inherit. A
simulator that instantiated `GreenhouseStore` would write synthetic data into
the owner's database and would make "simulation-only" impossible to guarantee.
The architecture proposal therefore excludes persistence from simulator mode by
construction, not by convention.

### 5.3 Simulation state machines

`services/pump_simulation.py` and `services/vent_simulation.py` implement
persistent, versioned, event-sourced-in-memory state machines. Their observable
properties, read from source and confirmed by the F04 evidence, are:

* creation requires a **literal** `simulation=true` **and**
  `simulation_confirmed=true`; a string `"true"` is rejected;
* transitions require `expected_version`, which defeats replay and stale
  clients;
* duplicate `event_id` values are idempotent, while conflicting payloads under
  the same id are refused;
* pump operations distinguish `acknowledged` from `confirmed`, and only the
  latter can carry a delivered volume;
* accounting keeps `reserved`, `delivered`, and `uncertain` as separate buckets;
* ventilation keeps Window A and Window B as **distinct resource keys**; an
  operation on one window is not readable through the other, and a change on A
  does not advance B's version.

These are precisely the properties a simulator studio needs, and they already
exist. Reimplementing them in the client would create a second, divergent
semantics — the "shadow implementation" failure mode V4 §7.3 warns against.

### 5.4 Rules and models

The rule layer is split into R1 (`rules/rule1_soil_analysis.py`), R2
(`rules/rule2_comprehensive.py`), R3 (greenhouse climate via
`services/vent_controller.py`), R4 (`services/rule4_simulation.py` and
`rules/rule4_dynamic.py`), and R5 (`agrisense/rule5_guidance.py`). The model
layer is registered in `agrisense/registry.py` (`CROPS = ('cucumber','tomato')`)
and configured in `config/crop_models.json`, where `default_crop` is `tomato`
and both configured crops are `enabled: true`.

Three properties matter for a GUI contract:

* **Rule 5 is advisory by construction.** Its guidance carries
  `automatic_treatment: false`, `agronomist_approved: false`, and
  `diagnosis_confirmed: false`; below 0.60 confidence the result is
  `inconclusive`. A UI that renders a class label without those flags would be
  making a claim the backend explicitly declines to make.
* **Disease inference is fail-closed.** Unsupported MIME returns 415, corrupt
  bytes return 422, and an unavailable model returns 503 with an explicit
  unavailability marker. None of these may be converted into a placeholder
  prediction.
* **Catalog eligibility is not model availability.** Twenty profiles exist
  (18 active; `wheat` and `maize` archived), but only tomato and cucumber have
  climate models. The API exposes the two sets separately and does not compute a
  join, so the GUI must display two separate facts.

## 6. The fifteen-channel vocabulary

The fifteen channels are defined in the F04 main-node simulator
(`iot/f04_main_node.py`, SHA-256 `84adfdad…`) and documented in
`06_G3_MAIN_NODE_SIMULATOR.md`. They are **not** a REST contract: no endpoint in
this tree emits them, and the REST sensor registry uses a different vocabulary.

| # | Channel | Unit | Native type | Model-contract relation |
|---|---|---|---|---|
| 1 | `temperature` | °C | calibrated float | not directly named |
| 2 | `humidity` | `%` (simulator) / `%RH` (contract) | calibrated float | `Rhair` |
| 3 | `pressure` | hPa | calibrated float | not consumed by the current contract |
| 4 | `soil_moisture` | %VWC | calibrated float | optional Rule 4 input; registry entry disabled |
| 5 | `soil_temperature` | °C | calibrated float | not a named model feature |
| 6 | `soil_ph` | pH | calibrated float | not a named model feature |
| 7 | `soil_ec` | mS/cm (simulator) / µS/cm (inventory) | calibrated float | not a named model feature |
| 8 | `soil_nitrogen` | mg/kg | calibrated float | not a named model feature |
| 9 | `soil_phosphorus` | mg/kg | calibrated float | not a named model feature |
| 10 | `soil_potassium` | mg/kg | calibrated float | not a named model feature |
| 11 | `illuminance` | lux | calibrated float | not PPFD; not Iglob |
| 12 | `raw_adc` | count | raw ADC | not CO2; no ppm derivation |
| 13 | `flow_pulses` | count | cumulative pulses | not litres; not flow |
| 14 | `float_low` | bool | discrete switch | not a level |
| 15 | `float_high` | bool | discrete switch | not a level |

Four conversions are explicitly refused by the simulator, each raising a
`NodeRefused`:

* `co2_ppm_from_raw` — an MQ-135 analogue count is not a calibrated CO2
  concentration;
* `ppfd_from_lux` — lux is not PPFD; the conversion factor is unverified;
* `litres_from_pulses` — no calibrated pulses-per-litre coefficient is
  established;
* `tank_percentage` — two discrete floats define three bands plus a
  contradiction case, not a continuous level.

The F04 mutation matrix killed attempts to make each of these conversions
succeed, and the surviving control is `G3_h`: a nominal fifteen-channel
observation admitted into the real F02 path. That control is the load-bearing
one, because it is the only one that proves the vocabulary is *transportable*,
not merely well-typed.

**Why this matters for the GUI.** The tempting design is a "derived values"
panel: CO2 estimate, PPFD estimate, litres delivered, tank level percent. Every
one of those would be an uncalibrated fabrication dressed as a measurement. The
contract matrix therefore records `P3-B-20` as a prohibition, and the channel
records carry explicit "not this" notes rather than a conversion column.

## 7. The six canonical journeys

`config/workflow_graph.json` (SHA-256 `1ff2c55c…`) defines six plans. The
canonical journey identifiers J1–J6 are used consistently across V3, V4, and the
A4 fixture set.

| Journey | Environment | Intent | Chain |
|---|---|---|---|
| **J1** | open field | `plant_selected_crop` | rule1 → weather_context → rule2 |
| **J2** | open field | `recommend_crop` | rule1 → weather_context → rule2 |
| **J3** | open field | `monitor_existing_crop` | rule1 → weather_context → rule4 → disease_model → rule5 |
| **J4** | greenhouse | `plant_selected_crop` | rule1 → greenhouse_observations → rule2 |
| **J5** | greenhouse | `recommend_crop` | rule1 → greenhouse_observations → rule2 |
| **J6** | greenhouse | `monitor_existing_crop` | rule1 → climate_model → rule3 → rule4 → disease_model → rule5 |

Four properties of this graph are contractual:

1. **Every plan states "No actuation."** The graph describes processing order, not
   authority.
2. **Rule 4 is an optional independent branch in J3 and J6**, never a gate on the
   disease branch. A failure in one must not suppress the other.
3. **J3 has no greenhouse prediction and no ventilation.** Open-field monitoring
   cannot reach the vent controller.
4. **J6 is the only journey that combines climate modelling, ventilation,
   irrigation, and disease guidance.** It is also the journey with the most
   independent failure points, which is why partial-failure handling matters most
   there.

The six journeys are implemented as a single endpoint pair:
`POST /api/v1/workflow/evaluate` (all six) and
`POST /api/v1/workflow/monitor` (multipart, `monitor_existing_crop` only, with
an optional image). `WorkflowRequest` uses `extra="forbid"`, so an unknown field
is a 422 rather than a silent ignore — a property the GUI contract depends on,
because a typo in a synthetic payload must fail loudly rather than produce a
plausible-looking result.

## 8. Capability classification

### 8.1 Vocabulary

Six values are permitted, and no others:

| Value | Meaning applied here |
|---|---|
| `IMPLEMENTED_VERIFIED` | Executed and observed in this checkpoint at the recorded commit. |
| `IMPLEMENTED_NOT_VERIFIED` | Present in committed source at the recorded commit; not executed in this environment. |
| `SIMULATION_ONLY` | Exists only inside a simulator or synthetic fixture; no physical or production path. |
| `PROPOSED_MOCK_ONLY` | Described or mocked, with no accepted implementation; fixtures are explicitly synthetic. |
| `BLOCKED` | A named prerequisite or protected-contract change prevents implementation. |
| `NOT_APPLICABLE` | Deliberately out of scope for this release, with the reason recorded. |

### 8.2 Results

The matrix contains 99 records across nine functional areas. The distribution is
shown below; per-feature detail is in `FEATURE_CONTRACT_MATRIX.json`.

| Area | Records | Notes |
|---|---|---|
| A. Overview | 6 | Status, health, device presence, journey plans, configuration, capability limits. |
| B. Sensor Studio | 20 | 15 channel records (all `SIMULATION_ONLY`), registry, mapping, ingestion, quality, and the forbidden-conversion prohibition. |
| C. Six-Journey Builder | 12 | Six journey records plus image path, eligibility, preplant safety, open-field vent guard, and cadence gating. |
| D. AI / Rule / Component Diagnostics | 12 | R1–R5, dependency preview, component registry, model registry, disease inference, abstention, activation (not applicable), failure propagation. |
| E. Irrigation | 12 | Resource identity, operation create/read/list, accounting, state read/write, confirmed dose, ACK semantics, uncertainty, stop correlation. |
| F. Ventilation A and B | 12 | Resource identity, initialization, evaluation, operation create/transition/read, safety observation, override lifecycle, partial-failure handling. |
| G. Camera | 9 | Capture request, admission, upload, validation, inference, guidance, heartbeat, non-image buffer, protected storage. |
| H. Alerts, Faults and Timeline | 7 | Incident store, severity semantics, buzzer, acknowledgement vs resolution, dedup/expiry, chronological timeline, push. |
| I. Diagnostics and Settings | 9 | Source profile, API base, compatibility, health probe, read-only status, theme, locale, export, reset. |

Counts by status: 66 `IMPLEMENTED_NOT_VERIFIED`, 17 `BLOCKED`, 15
`SIMULATION_ONLY`, 1 `NOT_APPLICABLE`, 0 `IMPLEMENTED_VERIFIED`, 0
`PROPOSED_MOCK_ONLY`.

**The zero `IMPLEMENTED_VERIFIED` count is the most important number in this
report.** It is not a finding that the backend is broken. It is a finding that
this environment could not import the backend: `fastapi`, `pydantic`,
`uvicorn`, `httpx`, and `pytest` are all absent (limitation L-01). A
discovery that reported otherwise would be reporting an intention, not a result.

**The 15 `SIMULATION_ONLY` records are exactly the 15 channels.** That is a
deliberate structural statement: none of the fifteen is claimed to be a
measurement. The simulator produces well-typed, correctly unit-labelled values
from synthetic sources; it does not read a sensor.

**The 17 `BLOCKED` records cluster in four groups:** camera capture and storage
(four), alerting and timeline (seven), export and reset (two), and
privileged/activation surfaces (the remainder). Each carries a named prerequisite
— G03 for camera, G04 for alerting, a reviewed activation contract for lifecycle
controls — rather than a vague "future work".

**The single `NOT_APPLICABLE` record** is component activation and rollback
(`P3-D-11`). Activation is not merely unimplemented; it is the subject of a
separate future gate (G05) and exposing a partial control would create an
unaudited authority path.

## 9. A4 prototype findings

A4 is absent from the pinned base and was inspected at its immutable commit
`40ed0c3f…`. Its conformance suite was executed against a read-only extraction:

* `check_gui_prototype.py` → `checks_run=563 failures=0`, exit 0, including
  deterministic bundle regeneration by byte comparison and re-hashing of all 60
  recorded manifest inputs;
* the same checker with `--self-test` → 4 of 4 negative controls correctly
  detected;
* `gui_smoke_test.cjs` → `checks=81 failures=0`, exit 0, exercising all twelve
  views in a DOM stub.

These are A4's own checks. They establish that the prototype is internally
consistent and deterministic; they do not establish that its fixtures describe
the backend. The full assessment, including per-element reuse decisions, is in
`A4_PROTOTYPE_REUSE_ASSESSMENT.md`.

Three findings from that assessment shape the architecture:

* The **view taxonomy** (journey views separated from subsystem views) is sound
  and maps cleanly onto the nine functional areas used here.
* The **defensive DOM discipline** — `textContent` and `setAttribute` only, no
  `innerHTML` with fixture data, every control `type="button"` with
  `data-sim="preview"`, no form, no file input, no inline handler, event log
  capped at 60 entries — is a set of rules worth adopting verbatim.
* The **fixture bundle** is not evidence. Its manifest records 57 endpoints,
  54 F01 vectors, 52 fixtures, 13 scenarios, and 12 views, and its hashes are
  reproducible; none of that makes its values real. Reusing it would launder
  synthetic numbers into a production-looking surface.

## 10. Architecture feasibility

A GUI is feasible against the present backend, but only within a narrower scope
than "an operator console" suggests. The binding constraints are:

* **Read paths are sufficient.** Every panel described in area A, B (registry
  and mapping), D (diagnostics), E (state and accounting), F (state and
  overrides), and I (versions) can be built from existing GET routes.
* **Write paths are deliberately narrow.** Only two irrigation writes exist, and
  both are privileged. No actuator write exists. A GUI that needs a write button
  for anything beyond those two surfaces needs a new backend contract, which is
  out of scope for this lane.
* **The simulator is reusable but must not persist.** Reusing
  `PumpSimulation`/`VentSimulation` gives correct semantics for free; reusing
  `GreenhouseStore` would destroy the simulation-only guarantee.
* **Three capabilities are structurally absent, not merely unimplemented:**
  a durable event ledger, an incident store, and camera capture admission. A
  timeline can be approximated from operation records but cannot be complete;
  alerts cannot be persisted; capture cannot be admitted. These are recorded as
  blockers with named gates (G03, G04) rather than approximated.
* **Inference is optional and must be visually distinct.** Real inference is
  available for registered crops when weights and the optional dependency are
  present; it is unavailable in this environment. The UI must render "inference
  unavailable" as a first-class state, never as a fixture value.

A method-level reading of the surface is not sufficient. Review of the GET
handlers found that `/api/v1/pump-simulation/operations`,
`/api/v1/pump-simulation/operations/{operation_id}` and
`/api/v1/pump-simulation/accounting` run `BEGIN IMMEDIATE` and lazily persist a
computed timeout, while `/api/v1/models/crops` caches a router in a module global
on first call. Those four routes are therefore excluded from the read-only
adapter even though they use GET; the eligible set is eighteen routes, not every
GET. This is recorded in the R1 correction set
(`evidence/P3-01-R1/INDEPENDENT_REVIEW_CORRECTIONS.md`) and in
`READ_ONLY_ADAPTER_ALLOWLIST.json`.

The resulting proposal — a read-only mode and an isolated, session-scoped
simulator mode sharing one shell with an explicit mode indicator — is recorded
in `P3_ARCHITECTURE_PROPOSAL.md`. It is a proposal. Six questions remain open
(§12 of that document), including where the timeline's ordering authority lives
and whether any simulator state should be persisted at all.

## 11. Focused validation summary

The checks below were executed; the full command log with exit codes is in
`05_FOCUSED_VALIDATION.md`.

| Check | Result |
|---|---|
| Repository identity and ancestry | PASS — remote, branch, HEAD, tree, parent, cleanliness all as pinned |
| Dependency object resolution | PASS — base parent, V4 blob, hardware-inventory blob, A4 commit, A7 commit all resolvable |
| A4 conformance suite | PASS — `checks_run=563 failures=0` |
| A4 negative-control self-test | PASS — 4/4 controls detected |
| A4 DOM-stub smoke test | PASS — `checks=81 failures=0` |
| A4 artifact hashes recomputed | PASS — bundle hash matches the manifest's recorded output hash |
| Manifest input hashes (60) | PASS — all matched |
| JSON validity of five machine-readable artefacts | PASS |
| Matrix schema, uniqueness, enumeration, referential integrity | PASS |
| Path-scope verification | PASS — diff confined to the delivery root |
| Credential / private-data scan | PASS — no credential value present |
| Generated-tree scan | PASS — no dependency trees created |
| Backend import smoke test | **NOT RUN — BLOCKED** (no `fastapi`) |
| Full backend regression | **NOT RUN — BLOCKED** (no `pytest`; out of scope) |
| Real-browser rendering of A4 | **NOT RUN — BLOCKED** (no browser binary) |

The three blocked checks are reported as blocked, not as passes. Each has a
named environmental cause and a stated consequence in
`07_KNOWN_LIMITATIONS.md`.

## 12. What remains unknown

The following questions are genuinely open and are recorded rather than
resolved by assumption:

* **Identity and authorization.** There is no user, tenant, or role model. `farm`
  and `plot` are partition keys. Any GUI that implies ownership boundaries would
  be inventing them. See `M3-G01` and `M3-B-RUNTIME-EXCEPTION-001`.
* **Freshness semantics.** No endpoint reports data age or staleness. A GUI can
  show a timestamp; it cannot honestly show a "live" indicator without a
  freshness policy that does not yet exist.
* **Event ordering.** Operation records carry timestamps, but there is no
  cross-source ordering authority. A reconstructed timeline would be a view of
  operation records, not a system history.
* **Camera capability.** The blocker is contractual (`capture_status` excluded
  from `INBOUND_DELIVERY_KINDS`) as well as functional. Removing it is a
  protected-contract change, not a GUI feature.
* **The meaning of some units.** `soil_ec`, `humidity`, and `raw_adc` each carry
  an unresolved unit or scale question (I-01…I-03). The GUI can display the
  ambiguity; it cannot settle it.
* **The true scope of "15 channels".** The simulator's vocabulary and the REST
  registry's vocabulary are not isomorphic. Which one the GUI presents as its
  primary sensor list is a product decision, not a technical one.

## 13. Conclusion

At the pinned commit the repository contains a substantial, carefully gated
backend: a 57-route FastAPI surface, a six-journey workflow engine, two
in-process simulation state machines with versioned transitions, an irrigation
persistence layer with privileged writes, and a rule/model layer whose guidance
is explicitly advisory. It also contains hard contractual limits — no capture
admission, no incident store, no event ledger, no export, no authentication
model — that a GUI cannot wish away.

The discovery supports a **narrow but real** engineering-GUI scope: a read-only
diagnostic view plus an isolated simulator that reuses the existing state
machines and never persists. It does not support an operator console with
actuation, a unified timeline, or alert management, and this checkpoint does
not claim otherwise.

The A4 prototype contributes a proven presentation taxonomy and a conformance
methodology. It does not contribute data, inference, or actuator semantics, and
its fixture bundle must not be mistaken for evidence.

Accordingly the disposition is
`P3_01_DISCOVERY_PUBLISHED_PENDING_INDEPENDENT_REVIEW`. The artefacts are
complete against the Assignment 01 deliverable list and traceable to named
commits and hashes. They are not accepted, not production-ready, and not a
substitute for the G05/G06 gates.
