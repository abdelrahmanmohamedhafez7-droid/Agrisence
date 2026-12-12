# P3 Architecture Proposal — Engineering GUI & Simulator Studio

**Document type:** design proposal. **Not an implementation, not an approval, not
an acceptance.** Nothing in this document is code, a committed contract, or a
claim of feasibility beyond what the cited evidence supports.

**Baseline:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (immutable base
`a3ee12cd525292a9c8678ed53597bb0321155aba`). **A4 reference:** immutable commit
`40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9`.

## 1. Scope and constraints carried from V4 §7.3

V4 §7.3 requires the engineering GUI to preserve ten properties. They are
restated here as hard constraints on any future implementation, not as features
already delivered:

1. A **separate read-only real-data view** and an **isolated simulator**, never
   one blended surface.
2. **J1–J6 scenario presets** matching the six canonical journeys.
3. **Editable, explicitly synthetic sensor and image inputs.**
4. **Optional actual model inference**, clearly distinct from fixture data.
5. **Version, registry and compatibility diagnostics.**
6. A **command and event timeline**.
7. **Camera, fault and reconnection tests.**
8. **Simulation-only reset/restart.**
9. **Evidence export.**
10. **No shadow calculations** and **no real actuation from the simulator**.

V4 §7.3 also states the GUI must not be a shadow implementation of any backend
algorithm. This proposal therefore treats the backend as the single source of
truth for rule evaluation, model inference, and accounting, and treats the GUI
as a client that either calls those services or, in simulator mode, exercises
*separate* simulation doubles whose outputs are labelled as synthetic.

Two further constraints from V4 are binding:

* **§4.2.5 MOD-01…MOD-12** remains the mandatory modularity acceptance matrix.
  P3 may reference it; it cannot claim it, and nothing here should be read as a
  modularity result.
* **§6.7 G05/G06** acceptance remains future. This proposal does not satisfy,
  partially satisfy, or pre-empt either gate.

## 2. Existing substrate (what can actually be reused)

| Substrate | Commit | Reuse classification | Notes |
|---|---|---|---|
| Canonical FastAPI application | `ad0ee98…` | **Reusable as the read API** | 2,743 lines; 57 route registrations in total — 51 declared in `api/app.py`, 2 from the `api/unified_workflow.py` router, and 4 disease routes appended by path from `agrisense/api.py`. No new route is needed for a read-only view. |
| `services/pump_simulation.py`, `services/vent_simulation.py` | `ad0ee98…` | **Reusable as the simulator core** | Both are pure in-process state machines with explicit simulation double opt-in; neither touches hardware. |
| `services/rule4_simulation.py`, `services/vent_controller.py` | `ad0ee98…` | **Reusable as decision logic** | Rule 4 and Rule 3 decisions are computed in-process; the GUI may display them but must not recompute them. |
| `services/persistence.py` (`GreenhouseStore`) | `ad0ee98…` | **Not reusable for simulation** | It creates the SQLite file and opens a WAL database on construction; importing `api.app` constructs a process-wide store at module scope. A simulator must not share this store. |
| `agrisense/rule5_guidance.py` | `ad0ee98…` | **Reusable as guidance logic** | Guidance is advisory; it never authorizes treatment. |
| `data_collection/sensors_manager.py` | `ad0ee98…` | **Reusable for synthetic ingestion** | Its validation is the natural place to reject unknown keys, disabled sensors, and conflicting sources. |
| A4 prototype (`gui-prototype/`) | `40ed0c3f…` | **Partially reusable as presentation reference** | 12 views, static fixtures, zero network I/O. Not reusable as a data layer; see `A4_PROTOTYPE_REUSE_ASSESSMENT.md`. |
| A4 conformance harness | `40ed0c3f…` | **Reusable as a test harness pattern** | `check_gui_prototype.py` and `gui_smoke_test.cjs` demonstrate a deterministic, self-testing conformance approach that can be re-pointed at a future implementation. |

## 3. Process and deployment topology

```
┌────────────────────────────────────────────────────────────────────┐
│ Operator browser (client)                                          │
│  ├─ Read-only mode ──┐                                             │
│  └─ Simulator mode ──┤                                             │
└───────────┬──────────┴─────────────────────────────────────────────┘
            │ HTTPS (approved origin only)
     ┌──────▼───────┐        ┌───────────────────────────────┐
     │ API gateway  │        │ Isolated simulation worker    │
     │ (existing)   │        │  · PumpSimulation double      │
     └──────┬───────┘        │  · VentSimulation double      │
            │                │  · rule4 / vent decision      │
            ▼                │  · synthetic sensor bus       │
┌───────────────────────┐   └───────────────┬───────────────┘
│ Canonical FastAPI app │                   │
│ (read-only endpoints) │                   │
└───────────────────────┘                   │
        │                                   │
        ▼                                   ▼
┌───────────────────────┐        ┌───────────────────────┐
│ SQLite (owner data)   │        │ In-memory only        │
│ never written by GUI  │        │ never persisted       │
└───────────────────────┘        └───────────────────────┘
```

Three properties of this topology are deliberate:

* **The simulator has no database.** It runs in-process and dies with the
  session. That is the structural guarantee behind "simulation-only reset":
  there is nothing durable to corrupt.
* **The read-only view has no write path.** It calls only `GET` routes and, for
  `POST /api/v1/readings`, the synthetic-ingestion route, which writes to the
  in-memory cadence buffer only.
* **No path connects the simulator to the actuator.** The pump and vent
  simulations expose `physical_pump_command: false` and
  `physical_actuation: false`; the GUI must preserve those fields rather than
  drop them.

## 4. Read-only real-data view

### 4.1 Which routes

| Panel | Route | Method | Mutating? |
|---|---|---|---|
| System status | `/api/v1/integration/status` | GET | no |
| Health | `/api/v1/health` | GET | no |
| Device presence | `/api/v1/iot/status` | GET | no |
| Sensor registry | `/api/v1/sensors/registry` | GET | no |
| Feature mapping | `/api/v1/sensors/mapping` | GET | no |
| Journey plans | `/api/v1/workflow/plan` | GET | no |
| Dependencies | `/api/v1/workflow/dependencies` | GET | no |
| Component versions | `/api/v1/components` | GET | no |
| Crop model registry | `/api/v1/models/crops` | GET | no |
| Crop profiles | `/api/v1/profiles/crops` | GET | no |
| Irrigation state | `/api/v1/irrigation/state` | GET | no |
| Pump operations | `/api/v1/pump-simulation/operations` | GET | no |
| Pump accounting | `/api/v1/pump-simulation/accounting` | GET | no |
| Vent state | `/api/v1/vent-simulation/state` | GET | no |
| Vent overrides | `/api/v1/vent-simulation/overrides` | GET | no |
| Rule 5 evaluation (advisory) | `/api/v1/rules/5/evaluate` | POST | no durable write; returns guidance only |

### 4.2 Explicitly excluded from the read-only view

* `PUT /api/v1/irrigation/state` and `POST /api/v1/irrigation/confirmed-dose` —
  privileged, trusted-adapter-gated writes.
* `PUT|DELETE /api/v1/models/crops/{crop_id}`, `POST /api/v1/models/reload` —
  registry mutation.
* `PUT|DELETE /api/v1/sensors/registry/{sensor_id}`, `POST /api/v1/sensors/reload`.
* `PUT|DELETE /api/v1/profiles/crops/{crop_id}`, `POST /api/v1/profiles/reload`.
* `POST /api/v1/cycle` — advances the cadence buffer.
* `DELETE /api/v1/readings` — clears the in-memory buffer.
* `POST /api/v1/vent-simulation/overrides` and `/release` — privileged actuator
  authority, even in simulation.

The exclusion is not cosmetic. Several of these routes accept a caller-supplied
identifier and mutate process state; exposing them in a browser would turn a
read-only surface into a write surface.

## 5. Simulator mode

### 5.1 Simulation doubles

The simulator reuses the *existing* `PumpSimulation` and `VentSimulation` state
machines rather than reimplementing them. That choice has three consequences:

1. The transition tables, version checks, and idempotent-event rules stay in one
   place; the GUI cannot drift from the backend's semantics.
2. A simulation result is directly comparable with a backend result, which is
   what makes the "isolated simulator" property meaningful.
3. Any future change to the state machine propagates to the simulator without a
   second implementation.

The simulator is **not** permitted to instantiate `GreenhouseStore`. It also must
not call `PUT /api/v1/irrigation/state`, because that route is the trusted-adapter
write path and would make simulation indistinguishable from persistence.

### 5.2 Synthetic sensor inputs

Synthetic inputs enter through the same validation surface as real readings:
`data_collection/sensors_manager.process_reading`. Reusing that function means a
synthetic batch obeys the same unit, quality, timestamp-skew, and conflict rules
as a real one. The GUI labels every synthetic value with a `SYNTHETIC` marker and
never mixes synthetic and real values in one window without a visible separator.

### 5.3 Synthetic image inputs

A synthetic image is *not* an inference input. It is a test fixture for camera
UI states (capture, upload, validation failure, non-image buffer). If a user
requests inference, the GUI must switch to real inference or state explicitly
that no inference was performed. Mixing a synthetic image with an inference
result would fabricate a diagnostic claim.

### 5.4 The forbidden conversions

The simulator must not add any of the four conversions the F04 main node refuses:
`co2_ppm_from_raw`, `ppfd_from_lux`, `litres_from_pulses`, `tank_percentage`.
The GUI presents `raw_adc`, `flow_pulses`, `float_low` and `float_high` as raw
values with their native types. A "derived" display would be a shadow
calculation of exactly the kind V4 §7.3 prohibits.

## 6. Command and event timeline

V4 §7.3 requires a command and event timeline. The backend does not expose one
(see `P3-A-06`, `P3-H-06`). Two options exist:

* **Option A (preferred):** extend the event projection surface in a future
  backend checkpoint, then render it. This keeps ordering authority in the
  backend.
* **Option B (interim):** reconstruct a timeline in the client from
  `pump-simulation/operations` and `vent-simulation/operations` reads. This is
  explicitly a *view of operation records*, not a general event ledger, and it
  cannot show ingest-side or device-side events.

Option B must label itself as such. Presenting it as a complete incident
history would misrepresent what the system knows.

## 7. Camera, fault and reconnection tests

### 7.1 Camera

Camera support in the GUI is limited to three states: *capture not available in
this release*, *image received (not inferred)*, and *inference unavailable*.
The F04 evidence establishes that `capture_status` is an accepted F01 up kind but
is excluded from `INBOUND_DELIVERY_KINDS`, and that no F02 capture path exists.
Building a parallel capture channel inside the GUI would bypass the reviewed
contract chain. The GUI therefore exposes the gap rather than working around it.

### 7.2 Faults

Fault surfacing in this release is limited to what the backend actually reports:
`fault_assessment` on vent state, `degraded`/`partial` markers on workflow
results, and explicit unavailability statuses. The full incident taxonomy
(severity, deduplication, acknowledgement, resolution, expiry) belongs to G04 and
is not approximated here.

### 7.3 Reconnection

Reconnection behaviour is an IoT-transport property. The GUI can display the
current connection state but cannot create reconnection semantics. Any "reconnect
test" control in the simulator exercises the simulator's own session boundary,
not a device transport, and must be labelled accordingly.

## 8. Version, registry and compatibility diagnostics

Three registries must be displayed separately and must never be collapsed into a
single "compatible" badge:

1. **Rules/component registry** (`/api/v1/components`): active versions of
   team rules and Rule 5 guidance.
2. **Model registry** (`/api/v1/models/crops`): configured crops and loaded
   crops.
3. **Crop-profile catalogue** (`/api/v1/profiles/crops`): eligible profiles,
   which include crops with no climate model.

A compatibility indicator may report *which* versions are present. It may not
report "supported" unless the backend exposes an explicit compatibility verdict;
today it does not.

## 9. Evidence export

An export must contain, at minimum: the checkpoint identity (backend commit, API
version, component versions), the journey and scenario identifiers, the synthetic
input manifest (so a reader can distinguish fixture from measurement), the
executed/skipped component list, and the simulator's synthetic flags. It must
not contain credentials, host paths, or owner personal data. Because no export
route exists today (`P3-I-08` is `BLOCKED`), this is a design requirement for a
future checkpoint, not a current capability.

## 10. Accessibility and responsive behaviour

The A4 prototype already demonstrates a baseline: `:focus-visible` outlines,
`prefers-reduced-motion` handling, a skip link, semantic landmarks, and a
responsive breakpoint at 720 px. Those properties should be preserved. They are
not sufficient for acceptance: no real assistive-technology pass was possible in
this environment (limitation L-02), so screen-reader behaviour remains unverified.

## 11. What this proposal deliberately does not do

* It does not add a backend route, a schema, a migration, or a registry entry.
* It does not reimplement any rule, model, or conversion in JavaScript.
* It does not introduce a shadow ledger of physical deliveries.
* It does not claim that the simulator's synthetic state equals a device state.
* It does not assume `M3-B-RUNTIME-EXCEPTION-001` is resolved.
* It does not claim MOD-01…MOD-12 modularity or G05/G06 acceptance.

## 12. Open design questions for a future checkpoint

| ID | Question | Why it matters | Current disposition |
|---|---|---|---|
| D-P3-01 | Should the read-only view and the simulator share one client shell or two separate applications? | A shared shell risks a mode-confusion bug where synthetic values are displayed beside real ones. | Proposal: one shell, one visible mode indicator, and a hard separator. Not decided. |
| D-P3-02 | Where does the event timeline's ordering authority live? | Client-side reconstruction cannot order ingest-side events. | Option A preferred; Option B acceptable only with an explicit label. |
| D-P3-03 | Is a durable event ledger in scope for this lane? | It is backend work and would cross lane boundaries. | Out of scope; record as a dependency. |
| D-P3-04 | Which identity model gates privileged routes? | Farm/plot is a partition key, not an authorization boundary. | Not resolved; see `M3-G01` and `M3-B-RUNTIME-EXCEPTION-001`. |
| D-P3-05 | Does the simulator persist anything at all? | Persistence would require a retention and reset policy. | Proposal: no persistence; session-only. Not decided. |
| D-P3-06 | How is "synthetic" rendered so it cannot be mistaken for measured? | The core safety property of the whole studio. | Proposal: a persistent banner plus a per-value marker; exact wording not yet decided. |
