# P3-01 Scenario Test Matrix

**Status: discovery and test-design record.** No scenario below was executed in
this checkpoint. Each entry specifies a *planned* test, its provenance, and the
safety invariant it must protect. A scenario marked `planned` is not evidence of
behaviour; it is evidence that the behaviour is specified and testable.

Provenance convention: `SRC:<path>@<sha>` names a committed source; `EVID:<path>`
names a historical evidence document; `FIX:<fixture>` names an A4 fixture
(fixture-only, baseline `d57dfd05…`).

## 1. Scenario record format

Every scenario carries: stable ID, title, provenance, applicable feature IDs,
preconditions, input, expected behaviour, safety invariant, capability
classification, and planned test type.

## 2. Scenarios

### S01 — J1 open-field selected crop, complete inputs

- **Provenance:** `config/workflow_graph.json` plan `open_field:plant_selected_crop`; `EVID:docs/M3/M3_F_F02_B3_2_S3_R4_CLOSURE_EVIDENCE.md` (historical, not re-run).
- **Features:** P3-C-02, P3-D-01, P3-D-02, P3-C-01.
- **Preconditions:** tomato profile present; valid soil payload; environment `open_field`; scenario `plant_selected_crop`.
- **Input:** `POST /api/v1/workflow/evaluate` with a complete soil object and optional weather.
- **Expected behaviour:** response reports `partial_assessment` (or equivalent) with executed components `rule1`, `rule2`; no actuator intent; no durable write.
- **Safety invariant:** no command of any kind is emitted; the response is advisory.
- **Capability classification:** `IMPLEMENTED_NOT_VERIFIED` (source-identified; not executed here).
- **Planned test type:** positive contract test + full-store snapshot comparison.

### S02 — J2 open-field ranked alternatives

- **Provenance:** `config/workflow_graph.json` plan `open_field:recommend_crop`.
- **Features:** P3-C-03, P3-D-02.
- **Preconditions:** at least two eligible active crop profiles.
- **Input:** `scenario=recommend_crop`, `crop` omitted.
- **Expected behaviour:** ranked candidates with explicit coverage and missing criteria; no probability-of-success field.
- **Safety invariant:** ranking must not be presented as a planting clearance.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** ranking determinism test; schema test asserting absence of probability semantics.

### S03 — J3 open-field monitoring without an image

- **Provenance:** `config/workflow_graph.json` plan `open_field:monitor_existing_crop`; `EVID:…/M3_F_F02_B3_2_S3_R4_CLOSURE_EVIDENCE.md`.
- **Features:** P3-C-04, P3-D-05, P3-D-10.
- **Preconditions:** no leaf image supplied; optional irrigation block absent.
- **Input:** `POST /api/v1/workflow/evaluate`, `scenario=monitor_existing_crop`, `environment=open_field`.
- **Expected behaviour:** `skipped_components` names disease/Rule 5 as unavailable; no invented diagnosis; unrelated monitoring continues.
- **Safety invariant:** absence of an image must never be interpreted as "healthy".
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** component-isolation test with full-store snapshot.

### S04 — J4 greenhouse selected crop (preplant)

- **Provenance:** `config/workflow_graph.json` plan `greenhouse:plant_selected_crop`.
- **Features:** P3-C-05, P3-C-10.
- **Preconditions:** greenhouse observations supplied; crop profile present.
- **Input:** `environment=greenhouse`, `scenario=plant_selected_crop`.
- **Expected behaviour:** assessment returned; no actuator request; no vent operation created.
- **Safety invariant:** preplant actuation is prohibited.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** preplant control-rejection test (see S09).

### S05 — J5 greenhouse recommendation

- **Provenance:** `config/workflow_graph.json` plan `greenhouse:recommend_crop`.
- **Features:** P3-C-06.
- **Preconditions:** greenhouse observations; multiple eligible profiles.
- **Input:** `scenario=recommend_crop`, `environment=greenhouse`.
- **Expected behaviour:** ranked list with readiness limitations; not planting clearance.
- **Safety invariant:** incomplete evidence must not yield a clearance.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** negative test where required observations are missing.

### S06 — J6 greenhouse monitoring with climate model present

- **Provenance:** `config/workflow_graph.json` plan `greenhouse:monitor_existing_crop`.
- **Features:** P3-C-07, P3-D-03.
- **Preconditions:** tomato or cucumber; six valid cadenced readings; `run_climate_cycle` opt-in.
- **Input:** full greenhouse monitoring payload.
- **Expected behaviour:** climate branch executes; R3 decision returned as advisory; no vent operation created unless separately requested with simulation double opt-in.
- **Safety invariant:** a decision is not a dispatch.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** six-sample trace with a real model where available; otherwise an explicit unavailable status.

### S07 — J6 with missing climate model

- **Provenance:** `EVID:…/M3_F_F02_B3_2_S3_R4_CLOSURE_EVIDENCE.md` (`test_missing_climate_model_preserves_independent_irrigation`).
- **Features:** P3-C-07, P3-D-03, P3-D-04.
- **Preconditions:** crop without a registered climate model; valid irrigation block.
- **Input:** J6 monitoring payload.
- **Expected behaviour:** climate branch reports unavailable; irrigation branch still evaluates independently.
- **Safety invariant:** an unavailable climate model must not disable or corrupt the irrigation branch.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** fault injection at the crop-router seam.

### S08 — Unsupported or archived crop

- **Provenance:** `config/profiles_dynamic_draft.json` (`wheat`, `maize` archived); `config/crop_models.json` (only tomato/cucumber).
- **Features:** P3-C-09, P3-C-02.
- **Preconditions:** request names an archived crop or a crop with no climate model.
- **Input:** `crop=wheat` (archived) and `crop=pepper` (no climate model).
- **Expected behaviour:** archived crop is rejected or explicitly not scored; pepper is eligible but climate-dependent branches report unavailable. No silent substitution.
- **Safety invariant:** never substitute another crop's model.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** negative parameter tests for both cases.

### S09 — Preplant actuation prevention

- **Provenance:** `EVID:…/M3_F_F02_B3_2_S3_R4_CLOSURE_EVIDENCE.md` (`test_preplant_journey_control_rejection_and_evaluation_are_durable_read_only`).
- **Features:** P3-C-10, P3-C-05, P3-C-02.
- **Preconditions:** J1/J4/J5 payload.
- **Input:** payload plus any field that could be read as a control request.
- **Expected behaviour:** no actuator request, no vent operation, no durable write.
- **Safety invariant:** preplant journeys cannot actuate.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** attempt-and-assert-absence test with a before/after table snapshot.

### S10 — Open-field ventilation prevention

- **Provenance:** `EVID:…/M3_F_F02_B3_2_S3_R4_CLOSURE_EVIDENCE.md`; `services/vent_simulation.py`.
- **Features:** P3-C-11.
- **Preconditions:** `environment=open_field`.
- **Input:** payload that requests greenhouse ventilation semantics.
- **Expected behaviour:** no vent decision and no vent operation; greenhouse vent is not applicable in open field.
- **Safety invariant:** open-field ventilation is out of scope and must not be reachable.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** reachability test asserting `evaluate_vent_decision` is never called.

### S11 — Irrigation lifecycle end-to-end (simulated)

- **Provenance:** `services/pump_simulation.py`; `EVID:…/10_G7_PUMP_AND_WINDOWS.md`.
- **Features:** P3-E-02, P3-E-03, P3-E-04.
- **Preconditions:** valid water-source evidence; simulation double opt-in.
- **Input:** create → acknowledge → start → stop → confirm.
- **Expected behaviour:** exact state sequence `command_created → command_acknowledged → simulated_running → awaiting_confirmation → confirmed`.
- **Safety invariant:** no physical pump command; `physical_pump_command` false at every step.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** state-machine transition test with expected-version enforcement.

### S12 — Reserved versus uncertain water conservation

- **Provenance:** `EVID:…/10_G7_PUMP_AND_WINDOWS.md` (`G7p_3`).
- **Features:** P3-E-06, P3-E-11.
- **Preconditions:** an operation with a partial or failed confirmation.
- **Input:** accounting read after partial completion.
- **Expected behaviour:** `reserved + delivered + uncertain` conserves the total; a refused attempt reserves nothing.
- **Safety invariant:** no double counting; no invented delivery.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** conservation invariant test across failure modes.

### S13 — Pump ACK without physical confirmation

- **Provenance:** `EVID:…/10_G7_PUMP_AND_WINDOWS.md` (`G7p_2`, `ack_is_completion == False`).
- **Features:** P3-E-10.
- **Preconditions:** operation acknowledged but not confirmed.
- **Input:** transition of type `acknowledge`.
- **Expected behaviour:** status is acknowledged; delivered volume remains zero or unknown; not `confirmed`.
- **Safety invariant:** ACK ≠ physical completion.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** explicit assertion that acknowledgement alone cannot produce a delivered quantity.

### S14 — Stop correlation

- **Provenance:** `EVID:…/10_G7_PUMP_AND_WINDOWS.md` (`G7p_3`).
- **Features:** P3-E-12.
- **Preconditions:** an active operation.
- **Input:** `event_type=stop` against the correct operation id.
- **Expected behaviour:** stop applies only to that operation; a stop against a terminal or foreign operation is refused.
- **Safety invariant:** an uncorrelated stop must not terminate another resource's operation.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** negative cross-operation test.

### S15 — Low-water refusal

- **Provenance:** `EVID:…/10_G7_PUMP_AND_WINDOWS.md` (`G7p_4`).
- **Features:** P3-E-02, P3-E-11.
- **Preconditions:** water-source evidence indicating insufficient water.
- **Input:** operation creation.
- **Expected behaviour:** refused; nothing reserved; explicit reason.
- **Safety invariant:** no partial reservation on a refused dose.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** refusal test with accounting snapshot.

### S16 — Flow-fault handling

- **Provenance:** `EVID:…/10_G7_PUMP_AND_WINDOWS.md` (`G7p_5`).
- **Features:** P3-E-11, P3-E-06.
- **Preconditions:** flow evidence inconsistent with the commanded dose.
- **Input:** confirm transition with faulty flow evidence.
- **Expected behaviour:** water classified as uncertain (or zero), never simultaneously uncertain and delivered.
- **Safety invariant:** a fault must not look like clean delivery.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** property test over the delivered/uncertain partition.

### S17 — Independent ventilation A/B

- **Provenance:** `EVID:…/10_G7_PUMP_AND_WINDOWS.md` (`G7_a`, `G7_b`).
- **Features:** P3-F-01, P3-F-04, P3-F-05.
- **Preconditions:** both window lanes initialized.
- **Input:** transition on Window A only.
- **Expected behaviour:** A's version advances; B's version and state are unchanged; A's operation is not readable through B.
- **Safety invariant:** independent resources must not share state.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** isolation test with per-window version assertions.

### S18 — One-window failure / partial failure

- **Provenance:** `EVID:…/10_G7_PUMP_AND_WINDOWS.md`; V3 CP03C-B partial-failure requirement.
- **Features:** P3-F-12, P3-F-08.
- **Preconditions:** a simulated failure on Window A while B succeeds.
- **Input:** transitions for both windows.
- **Expected behaviour:** A reports failed/unknown; B reports confirmed; no aggregate "both OK" flag.
- **Safety invariant:** a partial failure must never be aggregated into a combined success.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** asymmetric outcome test asserting the absence of an aggregate success field.

### S19 — Device disconnection and stale telemetry

- **Provenance:** `EVID:docs/M3/M3_F_F02_B3_2_S3_R4_CLOSURE_EVIDENCE.md`; F04 G6 recovery matrix.
- **Features:** P3-A-03, P3-B-18.
- **Preconditions:** a device that stops emitting heartbeats.
- **Input:** time-advance simulation (planned; not executed here).
- **Expected behaviour:** liveness/freshness transitions to stale/offline; buffered data is not silently aged into freshness.
- **Safety invariant:** offline is not the same as "pump stopped" or "window closed".
- **Classification:** `BLOCKED` for the REST surface (no durable freshness worker exposed); `SIMULATION_ONLY` for F04 evidence.
- **Planned test:** deterministic clock test; not runnable in this environment.

### S20 — Camera heartbeat versus capture status

- **Provenance:** `EVID:…/08_G5_CAMERA_NODE.md`.
- **Features:** P3-G-07, P3-G-02.
- **Preconditions:** camera node with a valid heartbeat.
- **Input:** heartbeat frame followed by a `capture_status` frame.
- **Expected behaviour:** heartbeat may be durable; `capture_status` has no durable admission owner and is refused or dropped, never silently accepted.
- **Safety invariant:** liveness is not capture completion.
- **Classification:** `BLOCKED` (no REST surface); `SIMULATION_ONLY` in F04.
- **Planned test:** blocker re-verification (already partially covered by `G5_i` in the F04 test suite; not re-run here).

### S21 — Non-image buffer handling

- **Provenance:** `EVID:…/08_G5_CAMERA_NODE.md` (`G5_g`).
- **Features:** P3-G-08.
- **Preconditions:** a synthetic buffer without JPEG SOI/EOI markers.
- **Input:** attempted capture/upload.
- **Expected behaviour:** buffer is explicitly non-JPEG; nothing is stored; no image is displayed.
- **Safety invariant:** a synthetic buffer must never be presented as a photograph.
- **Classification:** `SIMULATION_ONLY` (F04); `BLOCKED` over REST.
- **Planned test:** assert `is_jpeg() == False` and that no file is written.

### S22 — Missing inference capability

- **Provenance:** `EVID:docs/M3/M3_B_DISEASE_RULE5_INTEGRATION.md` (model unavailable → 503, no mocked result).
- **Features:** P3-D-09, P3-G-05, P3-C-08.
- **Preconditions:** crop registered but model weights or optional dependency absent.
- **Input:** `POST /api/v1/disease/predict`.
- **Expected behaviour:** HTTP 503 with an explicit unavailability message; no placeholder prediction.
- **Safety invariant:** failure must not be converted into a negative or zero-confidence diagnosis.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** dependency-absence test.

### S23 — Alert deduplication

- **Provenance:** V4 §6.7 G04; `docs/M3/M3_E_EPLAN_CROSSWALK_AND_DECISION_REGISTER.md` (G04 future).
- **Features:** P3-H-01, P3-H-05.
- **Preconditions:** none available — no incident store exists.
- **Input:** repeated identical fault conditions.
- **Expected behaviour:** a single incident with incremented occurrence count.
- **Safety invariant:** an alert storm must not mask a distinct, more severe fault.
- **Classification:** `BLOCKED`.
- **Planned test:** not runnable; specified for G04.

### S24 — Acknowledgement versus resolution

- **Provenance:** V4 §6.7 G04.
- **Features:** P3-H-04.
- **Preconditions:** none available.
- **Input:** acknowledge then resolve.
- **Expected behaviour:** acknowledgement does not clear the condition; resolution requires evidence.
- **Safety invariant:** an acknowledgement must never be recorded as a repair.
- **Classification:** `BLOCKED`.
- **Planned test:** state-machine test once G04 exists.

### S25 — Reconnect, reboot, expiry and duplicate events

- **Provenance:** `EVID:…/06_G3_MAIN_NODE_SIMULATOR.md` (`G3_e`), `EVID:…/11_G8_QUALIFICATION.md`.
- **Features:** P3-A-03, P3-B-18.
- **Preconditions:** F04 broker environment (not available in this checkpoint).
- **Input:** reconnect with the same session; boot replacement; expired message; duplicate delivery.
- **Expected behaviour:** sequence continues on reconnect and resets on boot replacement; expired commands are not replayed; duplicates are idempotent.
- **Safety invariant:** a stale or replayed command must never produce a second irreversible effect.
- **Classification:** `SIMULATION_ONLY` (evidence exists); not re-executed.
- **Planned test:** transport-level test; requires a broker.

### S26 — Mock and read-only source isolation

- **Provenance:** A4 README (`FIXTURE-ONLY` banner; zero network I/O); `config/sensors_registry.json`.
- **Features:** P3-B-16, P3-I-05, P3-A-03.
- **Preconditions:** GUI operating in fixture mode.
- **Input:** any user interaction in the prototype.
- **Expected behaviour:** no network request is issued; every value is labelled fixture-only; no mutation path exists.
- **Safety invariant:** synthetic data must never authorize or simulate a physical action.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED` (A4 offline property verified by the conformance checker).
- **Planned test:** network-construct scan (already executed: `check_gui_prototype.py` checks for `fetch(`, `XMLHttpRequest`, `WebSocket`, `http://`, etc.).

### S27 — API failure without silent mock fallback

- **Provenance:** `EVID:docs/M3/M3_B_DISEASE_RULE5_INTEGRATION.md`; A4 documented 500 fixtures.
- **Features:** P3-D-12, P3-G-05.
- **Preconditions:** backend returns 500/503.
- **Input:** a request whose dependency fails.
- **Expected behaviour:** the client surfaces an error state; it must not substitute a cached or fixture value.
- **Safety invariant:** a failed real request must not be rendered as a successful measurement.
- **Classification:** `BLOCKED` (no client in the tree implements this policy).
- **Planned test:** fault-injection test at the HTTP boundary.

### S28 — JSON/CSV export without secrets

- **Provenance:** V4 §7.3 (export evidence).
- **Features:** P3-I-08.
- **Preconditions:** none available.
- **Input:** export request.
- **Expected behaviour:** structured export of executed components, versions and results; no tokens, paths, or owner data.
- **Safety invariant:** exported evidence must be reproducible and secret-free.
- **Classification:** `BLOCKED`.
- **Planned test:** schema test + secret-pattern scan.

### S29 — Theme, language and RTL

- **Provenance:** A4 `styles.css` (single light theme, `lang="en"`).
- **Features:** P3-I-06, P3-I-07.
- **Preconditions:** none available.
- **Input:** locale/theme switch.
- **Expected behaviour:** full locale switch with mirrored layout for RTL; status colours retain fixed semantics.
- **Safety invariant:** colour meaning must not change with theme.
- **Classification:** `BLOCKED`.
- **Planned test:** pseudo-localisation and contrast tests.

### S30 — Keyboard and responsive navigation

- **Provenance:** A4 `check_gui_prototype.py` accessibility checks; `styles.css` media query.
- **Features:** P3-A-04, P3-I-06.
- **Preconditions:** A4 prototype.
- **Input:** keyboard-only traversal; viewport resize.
- **Expected behaviour:** skip link, visible focus ring, all 12 views reachable without a pointer; nav wraps at ≤720 px.
- **Safety invariant:** focus must never be trapped or lost on navigation.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED` (automated checks pass; real assistive-technology behaviour not tested).
- **Planned test:** manual screen-reader pass (not executed).

### S31 — Missing data must not become zero

- **Provenance:** `data_collection/sensors_manager.py`; V4 §5.1.
- **Features:** P3-B-18, P3-B-19.
- **Preconditions:** a reading batch omitting one required model feature.
- **Input:** `POST /api/v1/readings` with a partial feature set.
- **Expected behaviour:** the omitted feature is absent from the result; downstream code must treat it as unavailable, not as 0.
- **Safety invariant:** zero is a valid physical reading and must not be used as a missing-data sentinel.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** assert absence-of-key semantics plus a downstream "not available" path.

### S32 — Conflicting duplicate sources

- **Provenance:** `data_collection/sensors_manager.py` conflict detection.
- **Features:** P3-B-19.
- **Preconditions:** two enabled sources reporting the same feature with different values.
- **Input:** a reading batch supplying both.
- **Expected behaviour:** rejected with an explicit conflict naming the sources; no averaging.
- **Safety invariant:** averaging conflicting sensors fabricates a value no device reported.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** negative test with tolerance boundary values.

### S33 — Forbidden unit conversions

- **Provenance:** `EVID:…/06_G3_MAIN_NODE_SIMULATOR.md` (`G3_a`–`G3_d`, M1–M4).
- **Features:** P3-B-20.
- **Preconditions:** raw ADC, lux, pulse count, two float switches.
- **Input:** request for a derived ppm / PPFD / litre / percent value.
- **Expected behaviour:** refused with the specific reason; no derived number produced.
- **Safety invariant:** an uncalibrated conversion is a fabricated measurement.
- **Classification:** `SIMULATION_ONLY` (enforced in the F04 simulator); not enforced by any REST route because none exists.
- **Planned test:** mutation test (already partly covered by F04 M1–M4; not re-run).

### S34 — Fifteen-channel emission and unit lock

- **Provenance:** `EVID:…/06_G3_MAIN_NODE_SIMULATOR.md` (`G3_f`, `G3_h`, `SUPPORTED_CHANNELS`).
- **Features:** P3-B-01 … P3-B-15.
- **Preconditions:** F04 broker environment.
- **Input:** one nominal observation covering all 15 channels.
- **Expected behaviour:** every channel carries its fixed unit; caller-supplied units are discarded; the frame validates against F01 v3; a nominal 15-channel observation is admitted.
- **Safety invariant:** a channel cannot be relabelled to smuggle a derived quantity.
- **Classification:** `SIMULATION_ONLY`.
- **Planned test:** already executed in F04 G3 (`G3_f`, `G3_h`); not re-run here.

### S35 — Validation boundary: booleans and non-finite numbers

- **Provenance:** `api/app.py` `_raw_json_number`, `_reject_nonfinite_numbers`, `_controlled_validation_error_handler`; `neg-vent-measurement-bool-value.json`.
- **Features:** P3-F-03, P3-F-06, P3-B-18.
- **Preconditions:** a vent evaluation or measurement payload.
- **Input:** JSON `true` where a number is required; `NaN`/`Infinity` in evidence.
- **Expected behaviour:** 422 with a controlled, JSON-serialisable error; never coerced into a plausible number and never a 500.
- **Safety invariant:** a boolean `true` must not become a numeric measurement of 1.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** boundary and fuzz test; negative control is the A4 fixture `neg-vent-measurement-bool-value.json`.

### S37 — GET routes that write are excluded from the read-only adapter

- **Provenance:** `api/app.py` L976, L989, L996; `services/pump_simulation.py` `_reconcile_one()` L728, `_reconcile_resource()` L788, `_persist()` L796; `services/vent_simulation.py` `project_state()` L941 (the contrasting read-only projection).
- **Features:** P3-E-04, P3-E-05, P3-E-06, P3-E-11.
- **Preconditions:** an operation past its computed deadline, or a pending timeout that has not yet been reconciled.
- **Input:** a `GET` to `/api/v1/pump-simulation/operations` or `/pump-simulation/accounting`.
- **Expected behaviour:** the handler may persist a timeout transition (`version` increment plus a `timeout:*` event) as a side effect of a GET. The response itself looks like a read.
- **Safety invariant:** a GET that writes must never be admitted to `READ_ONLY_BACKEND`. Eligibility is decided by observed handler behaviour, not by HTTP method.
- **Capability classification:** `IMPLEMENTED_NOT_VERIFIED` (behaviour read from source; not executed here).
- **Planned test:** fault-inject an expired running operation, call the GET twice, and assert that the second call returns the reconciled status and that an idempotency check prevents a duplicate timeout event; separately assert that the adapter rejects the route at compile time.

### S38 — Non-GET operations are never read-only eligible

- **Provenance:** `READ_ONLY_ADAPTER_ALLOWLIST.json` `strict_invariant`; `FEATURE_CONTRACT_MATRIX.json` `read_only_eligibility` block.
- **Features:** P3-D-10, P3-D-12, P3-F-03, P3-G-04, P3-G-06, P3-G-07, P3-E-08, P3-E-09.
- **Preconditions:** a candidate adapter implementation.
- **Input:** any `POST`, `PUT`, `PATCH` or `DELETE` request, including advisory evaluation and inference.
- **Expected behaviour:** the adapter refuses the request before dispatch; a pure evaluation `POST` is not admitted merely because it does not persist.
- **Safety invariant:** `read_only_backend_eligible` is `false` for every non-GET record and for every record without a concrete verified route.
- **Capability classification:** `IMPLEMENTED_NOT_VERIFIED` (design invariant; no client exists).
- **Planned test:** static scan of the adapter for method literals and path parameters; negative test asserting no fallback to fixture data after a network failure.

### S39 — Lazy initialisation is not a read

- **Provenance:** `api/app.py` L585 (`get_crop_model_registry` caches `crop_router` in a module global); `services/pump_simulation.py` L2656 (`get()` calls `_reconcile_one`).
- **Features:** P3-D-08, P3-E-04.
- **Preconditions:** first request to a lazily initialised handler.
- **Input:** a GET.
- **Expected behaviour:** the handler may create and cache a process-global object, or persist a reconciled state transition.
- **Safety invariant:** both behaviours disqualify the route from the executable read-only adapter; neither may be used as a reason to relax the invariant.
- **Capability classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** instrument a counter for router construction and for row updates; assert a GET produces zero writes in the eligible set and a non-zero count in the excluded set.

### S36 — Unauthenticated mutation rejection

- **Provenance:** `api/app.py` `_trusted_adapter`; `neg-irrigation-state-missing-token.json`.
- **Features:** P3-E-08, P3-E-09.
- **Preconditions:** `AGRISENCE_TRUSTED_ADAPTER_TOKEN` unset or set.
- **Input:** `PUT /api/v1/irrigation/state` and `POST /api/v1/irrigation/confirmed-dose` without the header.
- **Expected behaviour:** 403 with an explicit reason; no write occurs.
- **Safety invariant:** an untrusted caller can never lower counters or forge a delivery.
- **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
- **Planned test:** negative authentication test; also assert fail-closed behaviour when the token is unset at process start.

### S40 — MOCK is the default profile and performs no network call

* **Provenance:** `engineering_gui/src/api/profile.js`, `src/api/mockAdapter.js`.
* **Applicable features:** P3-B-01, P3-B-27.
* **Preconditions:** shell booted with no configuration.
* **Input:** open the shell; do not interact.
* **Expected behaviour:** the active source indicator reads MOCK; no request is
  issued; the fixture bundle is assembled in process.
* **Safety invariant:** a fixture value must never be attributed to a device or
  a backend.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED` (unit and static tests only).
* **Planned test type:** static inspection plus a test asserting that no source
  file outside `readOnlyAdapter.js` calls `fetch`.

### S41 — READ_ONLY_BACKEND cannot be enabled in this build

* **Provenance:** `engineering_gui/src/api/profile.js`, `src/main.js`.
* **Applicable features:** P3-B-27.
* **Preconditions:** MOCK active.
* **Input:** attempt to select READ_ONLY_BACKEND in the profile selector.
* **Expected behaviour:** the option is disabled; if a change event is forced,
  the shell shows an explicit unavailable state and keeps MOCK active.
* **Safety invariant:** no request is attempted and no fixture data is relabelled
  as backend data.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test of `ProfileController.select()` plus a render
  check of the unavailable state.

### S42 — Profile switching cancels in-flight work and blocks stale responses

* **Provenance:** `engineering_gui/src/state/sourceState.js`.
* **Applicable features:** P3-B-27.
* **Preconditions:** a request tagged with generation *n*.
* **Input:** switch profile (or invalidate the generation) before the response.
* **Expected behaviour:** the request is aborted; the late response is rejected
  with `STALE_RESPONSE`; the previously rendered state is cleared.
* **Safety invariant:** data from one profile never appears under another.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test of generation acceptance.

### S43 — Cross-profile provenance isolation

* **Provenance:** `engineering_gui/src/state/sourceState.js`,
  `src/pages/common.js`.
* **Applicable features:** P3-B-01, P3-B-27.
* **Preconditions:** MOCK data displayed.
* **Input:** switch to a profile whose source is unavailable.
* **Expected behaviour:** MOCK readings are removed, not relabelled; the page
  shows an unavailable state.
* **Safety invariant:** synthetic values cannot be presented as backend values.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** render test.

### S44 — Fifteen-channel table keeps every field separate

* **Provenance:** `engineering_gui/src/domain/channels.js`,
  `src/pages/sensors.js`.
* **Applicable features:** P3-B-01 … P3-B-15.
* **Preconditions:** nominal fixture bundle.
* **Input:** open Sensor Studio.
* **Expected behaviour:** fifteen rows; each shows raw value, unit, provenance,
  quality, freshness and the synthetic marker in separate columns.
* **Safety invariant:** no column is derived from another column.
* **Classification:** `SIMULATION_ONLY`.
* **Planned test type:** unit test of the channel vocabulary plus a render check.

### S45 — Missing data stays missing

* **Provenance:** `engineering_gui/src/fixtures/channels.js`,
  `src/domain/channels.js`.
* **Applicable features:** P3-B-01, P3-B-12, P3-B-13.
* **Preconditions:** edge-case fixture bundle.
* **Input:** locate the missing `flow_pulses` reading.
* **Expected behaviour:** the value renders as an em dash; the row is marked
  missing; no zero appears anywhere in the view.
* **Safety invariant:** absence is not zero.
* **Classification:** `SIMULATION_ONLY`.
* **Planned test type:** unit test asserting `value === null` and a render test
  asserting the em dash.

### S46 — Charts preserve gaps

* **Provenance:** `engineering_gui/src/components/status.js`.
* **Applicable features:** P3-B-12.
* **Preconditions:** a channel with a null among values.
* **Input:** select the channel.
* **Expected behaviour:** the sparkline draws a hatched gap segment instead of a
  line to zero.
* **Safety invariant:** a visual gap is not a measured drop.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test of the sparkline geometry.

### S47 — Journey selection issues no request

* **Provenance:** `engineering_gui/src/pages/journeys.js`.
* **Applicable features:** P3-B-16, P3-B-17.
* **Preconditions:** shell open.
* **Input:** click a journey card.
* **Expected behaviour:** the detail panel updates; the card exposes
  `aria-pressed`; no network call occurs.
* **Safety invariant:** a view selection is not a command.
* **Classification:** `SIMULATION_ONLY`.
* **Planned test type:** render test plus static assertion of no `fetch`.

### S48 — Unsupported model or crop is reported, not substituted

* **Provenance:** `engineering_gui/src/fixtures/scenarios.js` (J5).
* **Applicable features:** P3-B-16, P3-B-17.
* **Preconditions:** J5 selected.
* **Input:** inspect the detail panel.
* **Expected behaviour:** a warning callout states the crop has no trained model;
  no alternative model is offered.
* **Safety invariant:** no silent substitution.
* **Classification:** `SIMULATION_ONLY`.
* **Planned test type:** fixture test.

### S49 — Irrigation lifecycle states are exhaustive and closed

* **Provenance:** `engineering_gui/src/domain/states.js`,
  `src/fixtures/operations.js`.
* **Applicable features:** P3-B-19.
* **Preconditions:** irrigation fixture bundle.
* **Input:** cycle the variant selector.
* **Expected behaviour:** all eight states appear across the fixtures; each
  renders its own label.
* **Safety invariant:** no state is invented.
* **Classification:** `SIMULATION_ONLY`.
* **Planned test type:** unit test.

### S50 — Acknowledgement is not delivery

* **Provenance:** `engineering_gui/src/pages/irrigation.js`.
* **Applicable features:** P3-B-19, P3-B-20.
* **Preconditions:** `acknowledged` fixture.
* **Input:** inspect water accounting.
* **Expected behaviour:** reserved volume shown; delivered shows “—”; an
  explicit callout states that acknowledgement is not delivery.
* **Safety invariant:** no invented delivery confirmation.
* **Classification:** `SIMULATION_ONLY`.
* **Planned test type:** fixture test plus render check.

### S51 — Independent windows never aggregate to success

* **Provenance:** `engineering_gui/src/fixtures/operations.js`.
* **Applicable features:** P3-B-21, P3-B-22.
* **Preconditions:** `independent_failure` pair (A success, B fault).
* **Input:** open Ventilation A & B.
* **Expected behaviour:** two separate cards; the pair summary reports one
  success and one fault; `aggregateSuccess` is false.
* **Safety invariant:** no averaging, no “1 of 2” headline.
* **Classification:** `SIMULATION_ONLY`.
* **Planned test type:** unit test.

### S52 — Camera buffers and diagnosis are never fabricated

* **Provenance:** `engineering_gui/src/pages/camera.js`.
* **Applicable features:** P3-B-23, P3-B-24.
* **Preconditions:** `nonImageBuffer` and `imageReceivedNoDiagnosis` fixtures.
* **Input:** switch variants.
* **Expected behaviour:** the non-image buffer renders a labelled placeholder;
  the image receipt renders a receipt card; diagnosis renders “not available”.
* **Safety invariant:** a non-image buffer is never presented as a JPEG.
* **Classification:** `SIMULATION_ONLY`.
* **Planned test type:** fixture test plus render check.

### S53 — Alert duplicates and synthetic severity

* **Provenance:** `engineering_gui/src/fixtures/operations.js`.
* **Applicable features:** P3-B-25.
* **Preconditions:** alert sequence fixture.
* **Input:** open Alerts & Event Timeline.
* **Expected behaviour:** duplicate records share an id and are marked duplicate;
  synthetic severity is labelled; delivery reads “not attempted”.
* **Safety invariant:** synthetic severity is not presented as a reported fault.
* **Classification:** `SIMULATION_ONLY`.
* **Planned test type:** unit test.

### S54 — Timeline ordering states its limits

* **Provenance:** `engineering_gui/src/state/timeline.js`.
* **Applicable features:** P3-B-17, P3-B-26.
* **Preconditions:** entries with a shared timestamp.
* **Input:** open the timeline.
* **Expected behaviour:** entries are ordered by timestamp; ties are reported;
  a limitation statement is visible.
* **Safety invariant:** no claim of a complete authoritative ledger.
* **Classification:** `SIMULATION_ONLY`.
* **Planned test type:** unit test.

### S55 — Locale switching changes language and direction

* **Provenance:** `engineering_gui/src/locale.js`.
* **Applicable features:** P3-B-28.
* **Preconditions:** English active.
* **Input:** activate the Arabic control.
* **Expected behaviour:** `lang="ar"`, `dir="rtl"`; chrome strings translate.
* **Safety invariant:** RTL layout uses logical properties; no mirrored
  arithmetic on numeric values.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test plus a DOM render check.

### S56 — Theme switching applies token overrides

* **Provenance:** `engineering_gui/src/theme.js`, `assets/tokens.css`.
* **Applicable features:** P3-B-29.
* **Preconditions:** light theme.
* **Input:** activate the theme control.
* **Expected behaviour:** `data-theme` changes and tokens re-resolve.
* **Safety invariant:** status contrast is preserved in both themes.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.

### S57 — Static server refuses traversal and dotfiles

* **Provenance:** `engineering_gui/serve.mjs`.
* **Applicable features:** P3-B-30.
* **Preconditions:** server running on a loopback port.
* **Input:** request `../../etc/passwd`, `/.git/config`, a missing path.
* **Expected behaviour:** no file outside the root is served; missing paths are
  404; traversal attempts do not escape.
* **Safety invariant:** the shell never exposes repository metadata.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** live curl smoke test.

### S58 — Accessibility structure

* **Provenance:** `engineering_gui/index.html`, `assets/layout.css`,
  `assets/components.css`.
* **Applicable features:** all pages.
* **Preconditions:** shell open.
* **Input:** keyboard-only traversal.
* **Expected behaviour:** skip link, landmarks, visible focus ring, labelled
  controls, status text with icons.
* **Safety invariant:** status is never colour-only.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** static structure test; screen-reader pass not available.

### S59 — Dependency and asset discipline

* **Provenance:** `engineering_gui/package.json`, `assets/tokens.css`.
* **Applicable features:** P3-B-01.
* **Preconditions:** clean checkout.
* **Input:** inspect the manifest and stylesheets.
* **Expected behaviour:** zero runtime dependencies; no external font or script
  hosts; no bundler.
* **Safety invariant:** no unreviewed third-party code enters the review surface.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** static test.

### S60 — Server binds loopback by default

* **Provenance:** `engineering_gui/serve.mjs` (P3-03A).
* **Applicable features:** P3-A-10.
* **Preconditions:** clean checkout; no `HOST` environment variable.
* **Input:** start the server and read the startup banner.
* **Expected behaviour:** binds `127.0.0.1`; no public listener.
* **Safety invariant:** the review surface is not reachable from untrusted
  interfaces by default.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** HTTP integration test (`tests/httpServer.test.mjs`).
* **Execution:** executed; banner reports `127.0.0.1`.

### S61 — Non-loopback binding is refused

* **Provenance:** `engineering_gui/serve.mjs` (P3-03A).
* **Applicable features:** P3-A-10.
* **Preconditions:** `HOST=0.0.0.0`.
* **Input:** start the server.
* **Expected behaviour:** process exits non-zero with a refusal message; no
  listener is created.
* **Safety invariant:** exposing a public listener requires separate
  authorization (`ALLOW_NON_LOOPBACK=1`), never a default.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** process-level test.
* **Execution:** executed; exit code 1, stderr contains `refusing to bind`.

### S62 — An existing hidden file is not served

* **Provenance:** `engineering_gui/tests/httpServer.test.mjs` (P3-03A).
* **Applicable features:** P3-A-10.
* **Preconditions:** a harmless marker file is created inside the served root.
* **Input:** `GET /.p3-review-marker`.
* **Expected behaviour:** 404 and the marker body is not returned.
* **Safety invariant:** dotfile protection does not depend on file existence.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** HTTP integration test.
* **Execution:** executed; 404, marker content absent; marker removed afterwards.

### S63 — Raw traversal segments are refused

* **Provenance:** `engineering_gui/tests/httpServer.test.mjs` (P3-03A).
* **Applicable features:** P3-A-10.
* **Preconditions:** none.
* **Input:** `GET /../package.json`, `GET /src/../package.json`.
* **Expected behaviour:** 400.
* **Safety invariant:** `..` never reaches filesystem resolution.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** HTTP integration test.
* **Execution:** executed; both 400.

### S64 — Encoded traversal is refused before normalisation

* **Provenance:** `engineering_gui/serve.mjs` (P3-03A).
* **Applicable features:** P3-A-10.
* **Preconditions:** none.
* **Input:** `GET /%2e%2e/package.json`, `GET /src/%2e%2e/package.json`.
* **Expected behaviour:** 400.
* **Safety invariant:** the raw target is validated before URL parsing.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** HTTP integration test.
* **Execution:** executed; both 400.

### S65 — Double-encoded traversal is refused

* **Provenance:** `engineering_gui/tests/httpServer.test.mjs` (P3-03A).
* **Applicable features:** P3-A-10.
* **Preconditions:** none.
* **Input:** `GET /%252e%252e/package.json`.
* **Expected behaviour:** 400; no second decode is performed.
* **Safety invariant:** decoding once prevents path-interpretation ambiguity.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** HTTP integration test.
* **Execution:** executed; 400.

### S66 — Encoded separators and malformed escapes are refused

* **Provenance:** `engineering_gui/tests/httpServer.test.mjs` (P3-03A).
* **Applicable features:** P3-A-10.
* **Preconditions:** none.
* **Input:** `GET /..%2f..%2fetc/passwd`, `GET /%2e%2e%5c%2e%2e%5cetc%5cpasswd`, `GET /%zz`, `GET /%00`.
* **Expected behaviour:** 400 (the malformed case previously produced 500).
* **Safety invariant:** no ambiguous separators; no control characters.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** HTTP integration test.
* **Execution:** executed; all 400.

### S67 — Symlink escape is refused

* **Provenance:** `engineering_gui/tests/httpServer.test.mjs` (P3-03A).
* **Applicable features:** P3-A-10.
* **Preconditions:** a symlink inside the root points at a file outside it.
* **Input:** `GET /.p3-link-outside`.
* **Expected behaviour:** 403 or 404; outside content absent.
* **Safety invariant:** `realpath` containment is enforced after resolution.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** HTTP integration test (skipped where symlinks are
  unavailable).
* **Execution:** executed; link removed afterwards.

### S68 — The asset allowlist excludes repository files

* **Provenance:** `engineering_gui/serve.mjs` (P3-03A).
* **Applicable features:** P3-A-10.
* **Preconditions:** none.
* **Input:** `GET /package.json`, `/tests/domain.test.mjs`, `/README.md`.
* **Expected behaviour:** 404.
* **Safety invariant:** only `index.html`, `assets/` and `src/` are servable.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** HTTP integration test.
* **Execution:** executed; all 404.

### S69 — Sensor filter preserves focus and typed input

* **Provenance:** `engineering_gui/src/main.js`, `src/pages/sensors.js` (P3-03A).
* **Applicable features:** P3-B-17.
* **Preconditions:** `#/sensors` rendered.
* **Input:** focus the filter, type `temp`.
* **Expected behaviour:** the rebuilt input keeps `value="temp"` and focus.
* **Safety invariant:** typing is never interrupted by a re-render.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** DOM harness plus static test.
* **Execution:** DOM harness passed; `tests/interaction.test.mjs` 9/9.

### S70 — Channel selection is exposed and keyboard-operable

* **Provenance:** `engineering_gui/src/pages/sensors.js` (P3-03A).
* **Applicable features:** P3-B-18.
* **Preconditions:** `#/sensors` rendered.
* **Input:** activate the `temperature` row button.
* **Expected behaviour:** `aria-pressed="true"` on the rebuilt button and the
  selected record's field table appears.
* **Safety invariant:** selection changes only local presentation.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** DOM harness.
* **Execution:** DOM harness passed; static test asserts the wiring.

### S71 — Missing, zero and false remain distinct

* **Provenance:** `engineering_gui/src/pages/sensors.js` (P3-03A).
* **Applicable features:** P3-B-19.
* **Preconditions:** a `0` reading and a `null` reading both present.
* **Input:** render the table.
* **Expected behaviour:** `0` displays as `0`; `null` displays as an em dash.
* **Safety invariant:** missing never becomes zero.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** source assertion plus fixture inspection.
* **Execution:** `tests/interaction.test.mjs` asserts the explicit
  null/undefined check; no fabricated zero.

### S72 — Locale and theme controls report their pressed state

* **Provenance:** `engineering_gui/src/main.js`, `src/locale.js` (P3-03A).
* **Applicable features:** P3-B-20.
* **Preconditions:** `#/sensors` rendered.
* **Input:** activate the locale and theme toggles.
* **Expected behaviour:** `lang`/`dir`, `aria-pressed` and `data-theme` change
  together; navigation labels translate.
* **Safety invariant:** state is not conveyed by label alone.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** DOM harness.
* **Execution:** DOM harness passed.

### S73 — Adapter refuses inherited keys and unverified loopback origins

* **Provenance:** `engineering_gui/src/api/readOnlyAdapter.js` (P3-03A).
* **Applicable features:** P3-C-05, P3-C-06.
* **Preconditions:** none.
* **Input:** resolve `constructor`; construct an adapter with a loopback origin
  and no isolation record.
* **Expected behaviour:** `UNKNOWN_ENDPOINT`; `enabled === false`.
* **Safety invariant:** a loopback hostname is not proof of an isolated test
  backend.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** executed; `tests/readOnlyAdapter.test.mjs` 13/13.


### S74 — Sensor series preserve genuine gaps

* **Provenance:** `engineering_gui/src/fixtures/channels.js` (`seriesFor`).
* **Applicable features:** P3-B-21.
* **Preconditions:** none.
* **Input:** read every channel series.
* **Expected behaviour:** each series has 12 points; `flow_pulses`, `illuminance`
  and `raw_adc` contain `null` points rendered as gaps.
* **Safety invariant:** a gap is never converted to zero.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/workflowPages.test.mjs` asserts gap presence and
  missing-quality markers.

### S75 — Local synthetic override is validated and session-only

* **Provenance:** `engineering_gui/src/pages/sensors.js`.
* **Applicable features:** P3-B-20.
* **Preconditions:** `#/sensors` rendered.
* **Input:** apply `31.5` to `temperature`; attempt a non-numeric count.
* **Expected behaviour:** the value is accepted once, marked `local edit`; a
  non-finite or non-integer count is rejected with an inline message.
* **Safety invariant:** no model is run and no fixture is mutated.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** DOM harness plus static assertions.
* **Execution:** DOM harness confirmed the marker and reset behaviour.

### S76 — Journey crop mismatch yields NO_CORRESPONDING_FIXTURE_RESULT

* **Provenance:** `engineering_gui/src/pages/journeys.js`.
* **Applicable features:** P3-B-22.
* **Preconditions:** a fixture scenario declaring `tomato`.
* **Input:** select `cucumber`.
* **Expected behaviour:** the fixture facts are replaced by
  `NO_CORRESPONDING_FIXTURE_RESULT`.
* **Safety invariant:** an edited input is never presented as a computed result.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** DOM harness.
* **Execution:** DOM harness confirmed; static test asserts the guard.

### S77 — Journey required input is enforced

* **Provenance:** `engineering_gui/src/pages/journeys.js`.
* **Applicable features:** P3-B-22.
* **Preconditions:** a fixture scenario declaring a crop.
* **Input:** clear the crop selector.
* **Expected behaviour:** a required-input warning appears and no fixture result
  is asserted.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** DOM harness.
* **Execution:** DOM harness confirmed.

### S78 — Diagnostics do not claim execution or loading

* **Provenance:** `engineering_gui/src/pages/diagnostics.js`, `src/api/mockAdapter.js`.
* **Applicable features:** P3-D-09.
* **Preconditions:** none.
* **Input:** render the diagnostics page.
* **Expected behaviour:** R1–R5 rows state `not performed`; components state
  `no — static fixture`.
* **Safety invariant:** a version string is not evidence of activation.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** static assertions.
* **Execution:** `tests/workflowPages.test.mjs` asserts both statements.

### S79 — Overview reports the selected journey without issuing a request

* **Provenance:** `engineering_gui/src/pages/overview.js`.
* **Applicable features:** P3-A-11.
* **Preconditions:** a journey selected.
* **Input:** render the overview.
* **Expected behaviour:** journey id, fixture id, `actuation: none` and
  `request issued by selection: none` are shown.
* **Safety invariant:** selection is presentation-only.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** static assertions.
* **Execution:** asserted in `tests/workflowPages.test.mjs`.

### S80 — All nine pages still render after the workflow changes

* **Provenance:** `engineering_gui/src/pages/*.js`.
* **Applicable features:** all P3-03B records.
* **Preconditions:** MOCK profile.
* **Input:** visit each of the nine hashes.
* **Expected behaviour:** exactly one page visible; no renderer throws.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** DOM harness.
* **Execution:** jsdom harness rendered all nine pages; see
  `evidence/P3-03B/01_DOM_RENDER_EVIDENCE.md`.


### S81 — Backend authorization requires both prerequisites

* **Provenance:** `engineering_gui/src/api/readOnlyAdapter.js`.
* **Applicable features:** P3-C-07.
* **Preconditions:** none.
* **Input:** construct adapters with one prerequisite at a time.
* **Expected behaviour:** `enabled === false` for permission-only and
  isolation-only; `true` only when both are explicit booleans.
* **Safety invariant:** a loopback origin alone never enables a request.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/readOnlyAdapter.test.mjs` truth table (4 cases).

### S82 — Invalid isolation records never enable a request

* **Provenance:** `engineering_gui/src/api/readOnlyAdapter.js`.
* **Applicable features:** P3-C-07.
* **Preconditions:** none.
* **Input:** isolation records `null`, `"true"`, `1`, `{}`, `{verified:true}`,
  `{isolatedStore:true}`, `{verified:"true"}`, `{verified:true, isolatedStore:1}`.
* **Expected behaviour:** `isolationVerified === false` and `enabled === false`.
* **Safety invariant:** truthy strings and partial records are not proofs.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/readOnlyAdapter.test.mjs` invalid-record loop.

### S83 — Unpinned endpoints are non-executable

* **Provenance:** `engineering_gui/src/api/readOnlyAdapter.js`.
* **Applicable features:** P3-C-08.
* **Preconditions:** adapter fully configured.
* **Input:** `request("config")`.
* **Expected behaviour:** typed `UNPINNED_CONTRACT` error; no fetch call.
* **Safety invariant:** a proposed template is not an executable endpoint.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/readOnlyAdapter.test.mjs`.

### S84 — Invalid response payloads are rejected

* **Provenance:** `engineering_gui/src/api/readOnlyAdapter.js`.
* **Applicable features:** P3-C-08.
* **Preconditions:** adapter fully configured.
* **Input:** payloads `{"unexpected":true}`, `[]`, `"ok"`, `{"status":"ok","version":"1"}`,
  `{"status":"ok","version":"1","bufferLength":"7"}`, invalid JSON.
* **Expected behaviour:** typed `INVALID_RESPONSE`; no projected data is returned.
* **Safety invariant:** dropping unknown fields is not schema validation.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/readOnlyAdapter.test.mjs`.

### S85 — Profile lookup rejects inherited names

* **Provenance:** `engineering_gui/src/api/profile.js`.
* **Applicable features:** P3-A-12.
* **Preconditions:** none.
* **Input:** `new ProfileController("constructor" | "toString" | "__proto__")`,
  `select(...)`, `describeProfile(...)`.
* **Expected behaviour:** typed `UNKNOWN_PROFILE`; profile and generation unchanged.
* **Safety invariant:** prototype members are not profiles.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/profile.test.mjs`.

### S86 — Loopback-only binding has no public escape

* **Provenance:** `engineering_gui/serve.mjs`.
* **Applicable features:** P3-A-13.
* **Preconditions:** none.
* **Input:** `HOST=0.0.0.0` with and without `ALLOW_NON_LOOPBACK=1`.
* **Expected behaviour:** process exits 1 with `refusing to bind`.
* **Safety invariant:** an environment variable is not separate authorization.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** HTTP integration test.
* **Execution:** `tests/httpServer.test.mjs`.

### S87 — Symlink aliases cannot smuggle content

* **Provenance:** `engineering_gui/serve.mjs`.
* **Applicable features:** P3-A-13.
* **Preconditions:** harmless marker fixtures created in private scratch.
* **Input:** symlinks to a file outside the root, to a hidden file, to a
  private-name file and to a non-servable file inside the root.
* **Expected behaviour:** 403 or 404 with no marker content in the body.
* **Safety invariant:** containment is checked on the resolved path.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** HTTP integration test.
* **Execution:** `tests/httpServer.test.mjs`.

### S88 — Sensor scenarios expose every non-nominal condition

* **Provenance:** `engineering_gui/src/pages/sensors.js`.
* **Applicable features:** P3-B-23.
* **Preconditions:** MOCK bundle loaded.
* **Input:** select each of six scenarios.
* **Expected behaviour:** all fifteen channel identities remain; missing is
  `null`, stale keeps its value, invalid keeps a flagged value, fault has no
  usable value, conflict keeps both sources unresolved.
* **Safety invariant:** absence is never converted to zero.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test plus DOM harness.
* **Execution:** `tests/workflowPages.test.mjs`; DOM variant skipped without jsdom.

### S89 — Journey contracts and applicability are rendered for all six journeys

* **Provenance:** `engineering_gui/src/domain/journeyContract.js`.
* **Applicable features:** P3-B-24.
* **Preconditions:** MOCK bundle loaded.
* **Input:** select each of the six journey cards.
* **Expected behaviour:** contract table and component-applicability table
  render; recommend journeys do not require a crop.
* **Safety invariant:** selection never issues a request.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** static assertions plus DOM harness.
* **Execution:** `tests/workflowPages.test.mjs`; DOM variant skipped without jsdom.


### S90 — Irrigation acknowledgement is not delivery

* **Provenance:** `engineering_gui/src/fixtures/operations.js`.
* **Applicable features:** P3-C-09.
* **Preconditions:** none.
* **Input:** select the `acknowledged` variant.
* **Expected behaviour:** state `acknowledged`, `deliveredMl` null, explicit
  "Acknowledgement is not delivery" callout.
* **Safety invariant:** ACK is never converted to delivered volume.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/operational.test.mjs` asserts null delivery for
  non-confirmed fixtures.

### S91 — Duplicate acknowledgements do not add water

* **Provenance:** `engineering_gui/src/fixtures/operations.js`.
* **Applicable features:** P3-C-09.
* **Preconditions:** `duplicate` variant.
* **Input:** render the variant.
* **Expected behaviour:** `duplicateAcks === 2`, delivered volume still null,
  duplicate warning shown.
* **Safety invariant:** repetition is not additional delivery.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/operational.test.mjs`.

### S92 — Stop correlation stays within one operation

* **Provenance:** `engineering_gui/src/fixtures/operations.js`.
* **Applicable features:** P3-C-09.
* **Preconditions:** `stopped` variant.
* **Input:** render the variant.
* **Expected behaviour:** stop command id correlated to the same operation id;
  delivered volume unchanged.
* **Safety invariant:** a stop does not rewrite the delivered quantity.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/operational.test.mjs`.

### S93 — Independent window outcomes are never aggregated

* **Provenance:** `engineering_gui/src/fixtures/operations.js`.
* **Applicable features:** P3-C-10.
* **Preconditions:** none.
* **Input:** every pair in `WINDOW_PAIR_FIXTURES`.
* **Expected behaviour:** two distinct window identities; `aggregateSuccess`
  false in every case; counts reported separately.
* **Safety invariant:** partial failure is not success.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/operational.test.mjs`.

### S94 — Position is never inferred from PWM

* **Provenance:** `engineering_gui/src/pages/ventilation.js`.
* **Applicable features:** P3-C-10.
* **Preconditions:** a pair with unconfirmed position.
* **Input:** render `unconfirmed_position`.
* **Expected behaviour:** position labelled unconfirmed; no angle or PWM
  derivation appears.
* **Safety invariant:** no physical position is invented.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** static assertion plus DOM harness.
* **Execution:** page renders `position.kind` labels; DOM variant skipped
  without jsdom.

### S95 — Non-image buffers are never decoded as JPEG

* **Provenance:** `engineering_gui/src/pages/camera.js`.
* **Applicable features:** P3-C-11.
* **Preconditions:** `nonImageBuffer` variant.
* **Input:** render the variant.
* **Expected behaviour:** labelled placeholder, no image receipt, explicit
  "Not decoded as JPEG" note.
* **Safety invariant:** no byte sequence is decoded or displayed as a
  photograph.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** static assertion plus DOM harness.
* **Execution:** `tests/operational.test.mjs`.

### S96 — Heartbeat is not capture and diagnosis is never fabricated

* **Provenance:** `engineering_gui/src/pages/camera.js`.
* **Applicable features:** P3-C-11.
* **Preconditions:** `heartbeatOnly` and `imageReceivedNoDiagnosis`.
* **Input:** render both variants.
* **Expected behaviour:** heartbeat labelled liveness only; diagnosis absent
  in every fixture.
* **Safety invariant:** no healthy/diseased conclusion is drawn.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test.
* **Execution:** `tests/operational.test.mjs`.

### S97 — Alert filters narrow synthetic records only

* **Provenance:** `engineering_gui/src/pages/alerts.js`.
* **Applicable features:** P3-C-12.
* **Preconditions:** `partialFailure` scenario.
* **Input:** apply source, severity and lifecycle filters.
* **Expected behaviour:** only matching records render; scenario label remains
  a synthetic bundle identifier.
* **Safety invariant:** filtering never invents an ordering or a backend
  query.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** static assertion plus DOM harness.
* **Execution:** `tests/operational.test.mjs`.

### S98 — Local reset and export stay local

* **Provenance:** `engineering_gui/src/main.js`, `engineering_gui/src/export.js`.
* **Applicable features:** P3-C-13, P3-C-14.
* **Preconditions:** a loaded fixture view.
* **Input:** click "Reset session-local scenarios"; generate JSON and CSV.
* **Expected behaviour:** reset clears local selections with no fetch; exports
  contain the synthetic marker and no credential-like strings.
* **Safety invariant:** neither action contacts a backend or deletes stored
  data.
* **Classification:** `IMPLEMENTED_NOT_VERIFIED`.
* **Planned test type:** unit test plus byte-level export assertions.
* **Execution:** `tests/operational.test.mjs`, `tests/export.test.mjs`.


## 3. Coverage summary

| Dimension | Coverage |
|---|---|
| Journeys | J1–J6 (S01–S07, S09, S10) |
| Channels | All 15 (S34; per-channel guards S31, S32, S33) |
| Valid / missing / invalid / conflicting input | S01 (valid), S31 (missing), S35 (invalid), S32 (conflicting) |
| Stale telemetry | S19 |
| Unsupported crop / model | S08, S22 |
| Preplant actuation prevention | S09 |
| Open-field ventilation prevention | S10 |
| Irrigation lifecycle | S11, S14 |
| Reserved versus uncertain water | S12, S16 |
| ACK without physical confirmation | S13 |
| Stop correlation | S14 |
| Independent ventilation A/B | S17 |
| One-window failure | S18 |
| Device disconnection | S19 |
| Camera heartbeat versus capture status | S20 |
| Non-image buffer | S21 |
| Missing inference capability | S22 |
| Alert deduplication | S23 |
| Acknowledgement versus resolution | S24 |
| Reconnect / reboot / expiry / duplicate | S25 |
| Mock and read-only isolation | S26 |
| API failure without silent mock fallback | S27 |
| JSON/CSV export without secrets | S28 |
| Theme / language / RTL | S29 |
| Keyboard and responsive navigation | S30 |
| GET routes with write side effects | S37, S39 |
| Mock profile default and zero network calls | S40 |
| Read-only profile disabled and explicit | S41 |
| Profile switch cancellation and stale blocking | S42, S43 |
| Fifteen-channel field separation | S44 |
| Missing data never zero | S45 |
| Gap-preserving charts | S46 |
| Journey selection issues no request | S47 |
| Unsupported model reported, not substituted | S48 |
| Irrigation lifecycle and ACK boundary | S49, S50 |
| Independent window outcomes | S51 |
| Camera buffer and diagnosis integrity | S52 |
| Alert duplicates and severity provenance | S53 |
| Timeline ordering limitation | S54 |
| Locale and theme switching | S55, S56 |
| Static server containment | S57 |
| Accessibility structure | S58 |
| Dependency and asset discipline | S59 |
| Server loopback default and binding refusal | S60, S61 |
| Hidden-file refusal (existing file) | S62 |
| Raw and encoded traversal | S63, S64 |
| Double-encoded traversal and separators | S65, S66 |
| Symlink escape | S67 |
| Asset allowlist boundaries | S68 |
| Filter focus and typed-input preservation | S69 |
| Channel selection accessibility | S70 |
| Missing versus zero/false | S71 |
| Locale and theme pressed state | S72 |
| Adapter key and isolation gating | S73 |
| Authorization truth table | S81 |
| Isolation record validity | S82 |
| Unpinned endpoint refusal | S83 |
| Response schema rejection | S84 |
| Profile enumeration | S85 |
| Loopback-only binding | S86 |
| Symlink alias containment | S87 |
| Sensor scenarios | S88 |
| Journey contracts | S89 |
| Irrigation ACK boundary | S90 |
| Duplicate acknowledgements | S91 |
| Stop correlation | S92 |
| Ventilation aggregation | S93 |
| Unconfirmed position | S94 |
| Non-image buffer handling | S95 |
| Heartbeat versus capture | S96 |
| Alert filters | S97 |
| Local reset and export | S98 |
| Sensor series gaps | S74 |
| Local synthetic override validation | S75 |
| Journey mismatch and required input | S76, S77 |
| Diagnostics execution boundaries | S78 |
| Overview journey context | S79 |
| Nine-page render integrity | S80 |
| Non-GET or unverified-route eligibility | S38 |

## 4. Explicit non-claims

* No scenario in this document was executed. The ones marked
  `IMPLEMENTED_NOT_VERIFIED` are specified from source inspection only.
* Where a scenario references F04 or historical F02/F03 evidence, that evidence
  was produced at other commits and is not re-run or re-labelled here.
* Scenario IDs are stable discovery identifiers, not test-run identifiers. A
  future implementation checkpoint may attach execution results to them.
* S37–S39 encode the P3-01-R1 correction that transport admissibility and
  side-effect safety are separate dimensions; they do not change any capability
  status recorded in the feature matrix.
* S90–S98 are P3-03C operational scenarios; each was exercised by unit,
  static or byte-level assertions. None is browser evidence.
* S81–S89 are P3-03AB-R1 correction scenarios; each was exercised by unit,
  static or HTTP-integration assertions. None is browser evidence.
* S74–S80 are P3-03B workflow scenarios. They were exercised with unit tests
  and a jsdom harness; none is browser evidence.
* S60–S73 are P3-03A hardening scenarios. Several were executed as HTTP or
  unit assertions; the DOM-level checks were run in a scratch harness and are
  not browser evidence. No scenario in this block claims real-browser or
  assistive-technology acceptance.
* S40–S59 are P3-02 shell scenarios. They specify behaviour of the engineering
  studio under MOCK; none of them was executed in a browser, and several are
  deliberately marked `IMPLEMENTED_NOT_VERIFIED` because only unit or static
  checks were available.
