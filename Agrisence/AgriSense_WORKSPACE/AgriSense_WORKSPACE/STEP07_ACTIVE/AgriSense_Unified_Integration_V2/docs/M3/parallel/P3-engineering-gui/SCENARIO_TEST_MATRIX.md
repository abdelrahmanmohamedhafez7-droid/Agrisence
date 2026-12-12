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
