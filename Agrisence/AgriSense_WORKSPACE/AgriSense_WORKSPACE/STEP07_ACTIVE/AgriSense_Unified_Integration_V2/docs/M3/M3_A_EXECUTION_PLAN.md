# M3-A — M3-B → M3-G Execution Plan (Dependency-ordered)

**Baseline:** `a7393fb` (M2 evidence commit; code `5124748`; see acceptance report section 11 for run-by-run test logs)
**Date:** 2026-11-22 (UTC)
**Status:** PLANNED — NOT STARTED. M3-A is audit/docs only; no production
code will be changed in this milestone. This plan exists so M3-B through G are
scoped and ordered for owner review.

> **Correction notice (2026-11-22, PR #2 review):** This plan was corrected by the
> independent review of the M3-A draft. Current-state facts are kept separate
> from future owner-approved requirements. See "Corrections applied" below for
> the full edit log. M3-B is NOT yet started and must not be started in this
> milestone.

**Milestones (owner-approved):**

- **M3-B** — Disease/climate/rules + light integration (no NPK/soil-type,
  no irrigation/vent/embedded expansion).
- **M3-C** — NPK participation + soil type (owner-approved optional, corrected 2026-11-22).
- **M3-D** — Irrigation both environments + pump simulation (corrected 2026-11-22).
- **M3-E** — Vent logic + simulation (corrected 2026-11-22).
- **M3-F** — Continuous embedded bidirectional communication simulation +
  desired-vs-reported state (corrected 2026-11-22).
- **M3-G** — Six-journey integration + acceptance (corrected 2026-11-22).

---

## Corrections applied (2026-11-22, PR #2 independent review)

| # | Correction | Where applied |
|---|---|---|
| 1 | NPK — valid independent NPK MAY participate in a scientifically defensible nutritional assessment; EC-derived/incompatible must NOT affect decisions; no invented thresholds; distinguish nutrition assessment from pre-planting crop suitability | M3-C below |
| 2 | Soil type — optional; texture-specific interpretations where supported; moisture/water-holding/crop-root-zone; no arbitrary penalties; counterfactual tests required; advisory-only when criteria unavailable | M3-C below |
| 3 | Open-field irrigation — common Rule4-based decision architecture for both environments (not a standalone FAO-style estimate); water-source abstraction, interlocks when applicable, authoritative persisted state, dose/duration/limit/wait/flow/weather/rain evidence, pump simulation with actual software state transitions, distinct recommendation/command/receipt/execution/delivery states, no physical actuation | M3-D below |
| 4 | Vent control — software-only vent controller: desired/reported state, temp/humidity logic, outdoor conditions + safety gating, hysteresis, dwell/transition intervals, anti-chatter, manual override precedence, command expiry/ack/result, fault handling + hazard-dependent fail-safe, hardware disabled | M3-E below |
| 5 | Continuous embedded communication — working SOFTWARE SIMULATION of ongoing bidirectional comms (not a design doc): periodic telemetry/heartbeat, authenticated/scoped identity, durable command/event ledger, desired/reported states, idempotency, ack/feedback, retry/expiry/timeout, dup/stale rejection, reconnect reconciliation, watchdog/safe-state, manual overrides, pump/vent integration, restart + lost-comms tests | M3-F below |
| 6 | M3-G acceptance exceeds HTTP 200 checks — correct components, correct inputs, real inference, missing-artifact/dependency failure modes, disease→Rule5, climate→Rule3, independent Rule4 both environments, NPK/soil-type scenarios, pump/vent sim lifecycle, disconnect/reconnect/fault recovery, farm/plot isolation, persistence across restart, safety/no actuation, backward compat + M2 regression | M3-G below |
| 7 | M2 preservation — accepted M2 branch/PR #1/historical evidence immutable; future M3 branches MAY modify M2-inherited source files where approved; each change requires focused tests + full regression + versioned behavior/evidence record; optional fields absent preserve baseline behavior | Standing rule below |
| 8 | Tomato climate model reality — CatBoost output is diagnostics-only under `persistence_fallback`; GRU/Keras not loaded in M3-A env; plan a real isolated-environment load/inference attempt; mocks don't prove loadability; explicit blocker reporting; no silent retraining or artifact replacement | M3-B below |

---

## Standing rule (Correction 7) — M2 preservation

The following are **absolute**, never subject to M3 edits:

- The ACCEPTED M2 baseline branch (`arena/38ada4cb-agrisence`) and PR #1 are **never modified** by M3.
- Historical M2 evidence (`M2_verification/`, the M2 closeout chain, M2 evidence commits) is **never rewritten**.
- No M3 milestone may merge, retarget, or rewrite M2 content.

The following are **permitted** for M3 feature work:

- A future M3 feature branch **may** modify existing source files inherited from M2 (e.g. `rules/rule1_soil_analysis.py`, `rules/rule2_crop_suitability.py`, `rules/rule2_comprehensive.py`, `rules/rule4_dynamic.py`, `rules/rule3_dynamic.py`) **where necessary to implement an owner-approved new behavior**.
- Every such change requires:
  1. Focused regression tests demonstrating the new behavior,
  2. Full regression checks (existing suite green),
  3. A versioned behavior/evidence record documenting what changed, why, and what was validated,
  4. An explicit scope note identifying any accepted-baseline behavior that was intentionally changed (with owner approval).
- **Optional fields absent** (NPK, soil type, outdoor weather, etc.) must preserve baseline behavior — i.e. an absent optional field must not silently rerender a previously accepted decision.
- If a change to accepted behavior is required, it must be documented and approved, not slipped in.

This standing rule applies to M3-B through M3-G. It does NOT prohibit development; it requires honest, versioned changes.

---

## Dependency graph (what must exist before each milestone)

```
M3-B (foundation) ──┬──► M3-C (NPK + soil type)
                    │
                    ├──► M3-D (irrigation both environments + pump sim)
                    │
                    ├──► M3-E (vent logic + sim)
                    │
                    └──► M3-F (continuous embedded comms + feedback)
                                  ▲
                    M3-C ──────────┤
                    M3-D ──────────┤
                    M3-E ──────────┘
                                  │
                                  ▼
                          M3-G (six-journey integration + acceptance)
```

---

## M3-B — Disease/climate/rules + light integration

**Objective:** make the climate pipeline (tomato/cucumber) loadable and
verifiable in a deployment-suitable environment; verify disease models; wire
Rule 3/4/5 sim paths behind explicit gates; keep Rule 1/2 M2 behavior unchanged.

**Current-state honesty (do NOT misrepresent):**
- Tomato climate CatBoost output is **diagnostics-only** under
  `persistence_fallback`; it is NOT a validated future temperature forecast.
- The tomato GRU/Keras humidity path was **NOT loaded in the M3-A environment**
  (no TensorFlow, no Keras). Contract-level testing is in place; actual
  artifact loading is a deployment-environment task, not a current capability.
- Mocks are useful for contracts but **do not prove actual model loadability**.

**New requirement (owner-approved):**
- Tomato CatBoost temperature output remains diagnostics-only unless a real
  retraining ceremony is performed on a representative dataset by an
  authoritative owner. It must NOT be described as a validated future
  temperature forecast.
- The tomato GRU/Keras humidity path must receive a **real loading and inference
  attempt in a suitable isolated environment** with documented dependencies
  (e.g., Python 3.11, TensorFlow 2.20 / Keras 3 with `KERAS_BACKEND=torch`
  fallback). If dependencies remain unavailable, the blocker must be
  reported explicitly and a reproducible acceptance path defined
  (e.g., "blocked until TensorFlow is available; acceptance path = documented
  isolated-environment install + load logs + inference output").
- No silent retraining or replacement of scientific artifacts. Disease
  models remain research-only labeled (`validation_blocked_development_only` /
  `development_only_external_validation_pending`).

**Deliverables:**
1. Tomato climate CatBoost: verified loadable in the deployment environment; documented as diagnostics-only under `persistence_fallback`; never presented as a validated future temperature forecast.
2. Tomato climate GRU/Keras: real loading and inference attempt in a suitable isolated environment with documented dependencies. If blocked, explicit blocker + reproducible acceptance path. Do NOT substitute mocks for real artifact load.
3. Cucumber climate model verified loadable in the deployment environment.
4. Tomato + cucumber disease models verified loadable in the deployment environment (ultralytics + full opencv); research-only release labels retained.
5. Rule 3/Rule 4 simulated paths explicitly gated and documented; no silent actuation.
6. Light integration between disease inference and Rule 5 advisory.
7. Documentation: deployment notes for catboost/gru/lightgbm/xgboost/efficientnet/yolo.

**Components:** `models/prediction_pipeline.py`, `models/cucumber_prediction_pipeline.py`, `models/model_manager.py`, `models/model_adapters.py`, `agrisense/adapters.py`, `agrisense/registry.py`, `rules/rule3_dynamic.py`, `rules/rule4_dynamic.py`, `services/rule4_simulation.py`, `services/integration_dependency_gate.py`.

**Files (touched — future M3 branch):**
- `config/model_config.json` — deployment notes (NOT threshold values)
- `requirements*.txt` — confirmed deployment pins (no changes to locked contract)
- Optional: tests for the climate model load path in the deployment environment

**Tests:**
- `tests/test_cucumber_prediction_pipeline.py` (already covering real load)
- New: tomato climate pipeline load test with Keras/torch backend (skipped when unavailable — and the blocker must be REPORTED, not silently skipped, per the section above)
- Full suite (735 tests collected at baseline; re-counted each milestone) — must stay green

**Examples:**
- Tomato climate `predict()` end-to-end (with real Keras/torch if available, or explicit blocker otherwise)
- Cucumber disease `predict()` via HTTP `/api/v1/disease/predict`
- Tomato disease `predict()` via HTTP

**Dependencies:** none (foundation).

**Risk:** MEDIUM — training reproducibility. The persistence_fallback means the catboost forecast is retained for diagnostics only. New failure modes must fail closed.

**DoD (definition of done):**
- [ ] Cucumber climate model verified loadable in the deployment environment
- [ ] Tomato climate CatBoost verified loadable; documented as diagnostics-only under `persistence_fallback`
- [ ] Tomato GRU/Keras humidity path attempted in isolated environment; real load or explicit blocker reported
- [ ] Cucumber disease model loads via HTTP in deployment environment
- [ ] Tomato disease model loads via HTTP
- [ ] Tomato climate prediction runs (with caveat that temperature = persistence fallback; if GRU unavailable, humidity reported as blocked)
- [ ] Rule 3/4 simulation paths continue to never actuate
- [ ] Disease models remain research-only labeled
- [ ] Full suite green
- [ ] Evidence manifest with environment + SHA + test count + load logs + blocker status

**Evidence:** load logs, HTTP smoke results, environment manifest, test output, explicit blocker report if GRU unavailable.

---

## M3-C — NPK participation + soil type

**Objective (owner-approved, corrected 2026-11-22):** honor owner-approved optional requirements where they are scientifically defensible.

- **A. Optional NPK participation** — optional; valid, independent, method- and unit-consistent NPK measurements MAY participate in a scientifically defensible nutritional assessment when measurement method, units, crop/stage applicability and evidence-backed criteria are available.
- **B. Optional soil type** — optional; if present and valid, use defensible texture-specific interpretations where supported (moisture interpretation, water-holding behavior, crop/root-zone requirements).

**Rules for NPK participation (owner-approved):**
- NPK inputs remain OPTIONAL.
- Missing NPK must NEVER prevent ordinary crop evaluation.
- Unverified, EC-derived, device-reported-unverified or incompatible NPK measurements must NOT affect a decision.
- Valid independent NPK measurements may participate in a scientifically defensible nutritional assessment when method/units/crop/stage applicability and evidence-backed criteria are available.
- A bounded effect on the appropriate recommendation or assessment may be implemented ONLY where scientifically justified.
- Do NOT invent numerical weights, thresholds, nutrient adequacy or fertilizer doses.
- Clearly distinguish nutrition assessment (M3-C, nutrition-side) from pre-planting crop suitability (Rule 2, which remains soil+weather+observations).
- If adequate scientific criteria are unavailable, document the research gap rather than claiming a decision effect has been implemented.

**Rules for soil type (owner-approved):**
- Soil type is optional.
- If absent, existing workflows continue normally.
- If present and valid, use defensible texture-specific interpretations where supported.
- Consider moisture interpretation, water-holding behavior and crop/root-zone requirements.
- Do NOT invent arbitrary suitability penalties or bonuses.
- Distinguish soil type/texture from growing medium.
- Require counterfactual tests proving when the optional field genuinely changes an eligible assessment.
- Where criteria are unavailable, report advisory-only behavior and the research limitation honestly.

**Deliverables:**
1. Rule 1 NPK normalization + independent-vs-EC-derived-placeholder distinction (already implemented; extend to Rule 2 as informational-only until valid independent measurements with evidence-backed criteria are available).
2. Rule 2 NPK participation — bounded, scientifically defensible, applied only as a nutrition assessment distinct from pre-planting crop suitability. Where criteria are unavailable, the research gap is documented, not a fabricated effect.
3. Soil-type as optional recorded context — NEVER compared against a fabricated criterion; texture-specific advisory narrative where supported, advisory-only where unavailable.
4. Texture vs growing medium distinguished in documentation and code.
5. Documentation: owner-approved decisions on what NPK/soil-type MAY influence, with the scientific basis for each bounded effect.

**Components:** `rules/rule1_soil_analysis.py`, `rules/rule2_crop_suitability.py`, `rules/rule2_comprehensive.py`, `config/profiles_dynamic_draft.json` (advisory fields only; NO invented thresholds), `services/preplanting_service.py`.

**Files (touched — future M3 branch):**
- `rules/rule1_soil_analysis.py` — NPK normalization (extend to distinguish independent measurements explicitly)
- `rules/rule2_crop_suitability.py` — NPK/soil-type advisory + bounded participation (kept separate from crop suitability score)
- `rules/rule2_comprehensive.py` — same, discovery/ranking
- `config/profiles_dynamic_draft.json` — optional advisory fields (NOT threshold values)
- `services/preplanting_service.py` — NPK/soil-type context propagation

**Tests:**
- NPK independent-vs-EC-derived-placeholder distinction (EC-derived must NOT affect a decision)
- NPK participation: advisory-only where criteria unavailable; bounded effect where scientifically justified and criteria present
- Missing NPK must not prevent ordinary crop evaluation (counterfactual: absent NPK → baseline behavior unchanged)
- Soil-type recorded-but-not-scored where criteria unavailable (counterfactual: absent soil type → baseline behavior unchanged)
- Counterfactual: optional NPK/soil-type supplied → eligible assessment changes only when scientifically justified
- Full suite green

**Examples:**
- `analyze_soil` with `npk_mode=independent_sensor` → normalized, eligible for bounded nutritional assessment
- `analyze_soil` with `npk_mode=ec_derived_placeholder` → reported distinctly but never affects a decision
- `evaluate_crops` with soil_type supplied → advisory context; texture-specific interpretation where supported
- `evaluate_crops` with soil_type absent → baseline behavior unchanged

**Dependencies:** M3-B (foundation + CI green).

**Risk:** LOW — advisory participation only; no invented thresholds or fertilizer doses.

**DoD:**
- [ ] NPK independent vs EC-derived placeholder is reported distinctly
- [ ] Missing NPK never prevents ordinary crop evaluation (counterfactual test)
- [ ] EC-derived/unverified/incompatible NPK NEVER affects a decision
- [ ] Valid independent NPK MAY participate in a scientifically defensible nutrition assessment when method/units/crop/stage applicability/criteria are available
- [ ] Nutrition assessment clearly distinguished from pre-planting crop suitability
- [ ] Nutrition effect bounded where scientifically justified; research gap documented where not
- [ ] Soil type recorded as context; never fabricated
- [ ] Texture-specific advisory where supported; advisory-only where not
- [ ] Texture vs growing medium distinguished in documentation
- [ ] Optional NPK/soil type absent → baseline behavior unchanged (counterfactual)
- [ ] Counterfactual tests prove when the optional field genuinely changes an eligible assessment
- [ ] No invented thresholds, weights or doses
- [ ] Full suite green
- [ ] Evidence manifest

**Evidence:** advisory output records, counterfactual test outputs, evidence-backed criteria (or documented research gap).

---

## M3-D — Irrigation both environments + pump simulation

**Objective (owner-approved, corrected 2026-11-22):** make Rule 4 usable in BOTH environments (open field + greenhouse) as a **common Rule4-based irrigation decision architecture** — not a standalone FAO-style estimate.

**Open-field gap today:** `open_field_advice` exists but is not wired into the workflow. Journey 3 (open field monitor) does NOT execute `rule4_irrigation`.

**Target design (owner-approved):**
- Independent of successful climate-model execution.
- Validated soil moisture, methods and crop/stage context.
- Water source abstraction: tank, network or supported alternative.
- Tank interlocks only when applicable.
- Last irrigation and authoritative persisted state.
- Maximum dose, duration, daily/cycle limits and wait times.
- Flow feedback and delivery confirmation when available.
- Weather and rain effects only when appropriate evidence and validated rules support them.
- Pump simulation with actual software state transitions.
- Command acknowledgment and confirmation concepts.
- Explicit distinction among recommendation, simulated command, receipt, execution and verified delivery.
- No physical actuation.

**Deliverables:**
1. Common Rule4-based irrigation decision architecture usable in BOTH environments (greenhouse + open field), not a separate FAO-style estimate.
2. Open-field irrigation evaluation wired into the monitor journey (using the same decision path, with FAO-style estimate as a context input, not as the decision authority).
3. Water source abstraction — tank, network or supported alternative; interlocks only when applicable.
4. Pump simulation with actual software state transitions (idle → recommended → simulated-running → awaiting-confirmation → confirmed or failed); no physical actuation.
5. Explicit state machine: recommendation ≠ simulated command ≠ receipt ≠ execution ≠ verified delivery. The existing confirmed-dose ledger must NOT be confused with proof that a future pump was physically controlled.
6. Weather and rain effects only when appropriate evidence and validated rules support them.
7. Flow feedback and delivery confirmation when available.
8. Open-field + greenhouse Rule 4 paths documented and tested.

**Components:** `rules/rule4_dynamic.py`, `services/rule4_simulation.py`, `api/unified_workflow.py`, `services/persistence.py` (confirmed-dose ledger, irrigation states).

**Files (touched — future M3 branch):**
- `rules/rule4_dynamic.py` — common decision path across both environments
- `services/rule4_simulation.py` — pump simulation state machine additions
- `api/unified_workflow.py` — open-field irrigation branch + state machine wiring
- `services/persistence.py` — water source abstraction, confirmation flow, state machine persistence
- `config/irrigation_simulation_thresholds.json` — extend simulation thresholds (provisional, never production)

**Tests:**
- Open-field monitor journey executes `rule4_irrigation` (common path, not FAO-only)
- Water source abstraction (tank / network / alternative)
- Pump simulation state transitions (idle → recommended → simulated-running → awaiting-confirmation → confirmed/failed)
- State machine: recommendation vs simulated command vs receipt vs execution vs verified delivery — explicitly distinct
- Confirmation semantics: confirmed-dose ledger is NOT proof of future physical pump control
- Flow feedback and delivery confirmation when available
- Weather/rain effects only when evidence and validated rules support them
- Tank interlocks only when applicable
- Independent-of-climate (no gate)
- Full suite green

**Examples:**
- Open-field monitor journey with moisture/tank inputs → common Rule4 decision + pump simulation state
- Greenhouse monitor journey with pump simulation → simulated irrigation decision with distinct recommendation/command/receipt/execution/delivery states

**Dependencies:** M3-B, M3-C (NPK/soil-type as advisory inputs where available).

**Risk:** MEDIUM — irrigation logic is safety-adjacent; no actuation is a hard contract.

**DoD:**
- [ ] Common Rule4-based architecture for both environments
- [ ] Open-field irrigation wired into monitor journey
- [ ] Water source abstraction (tank/network/alternative)
- [ ] Pump simulation state machine with actual state transitions
- [ ] Recommendation ≠ simulated command ≠ receipt ≠ execution ≠ verified delivery — explicitly distinct
- [ ] Confirmed-dose ledger NOT presented as proof of future physical pump control
- [ ] Weather/rain only when validated rules support them
- [ ] Flow feedback and delivery confirmation when available
- [ ] Tank interlocks only when applicable
- [ ] Irrigation independent of climate-model execution
- [ ] No physical actuation
- [ ] Full suite green
- [ ] Evidence manifest

**Evidence:** journey capture, simulation output records, test outputs.

---

## M3-E — Vent logic + simulation

**Objective (owner-approved, corrected 2026-11-22):** provide a **testable software-only vent controller** — not only advisory wording.

**Required behavior:**
- Desired open/closed state.
- Simulated reported state.
- Temperature and humidity logic.
- Outdoor conditions and safety gating.
- Hysteresis.
- Minimum dwell/transition intervals.
- Anti-chatter.
- Manual override precedence.
- Command expiry, acknowledgment and result.
- Fault handling and safe-state policy.
- **Do NOT assume closing the vent is always the safe action under every failure condition. Specify hazard-dependent fail-safe behavior.**
- Keep all actual hardware interfaces disabled.

**Deliverables:**
1. Software-only vent controller with desired state → simulated reported state (no physical movement; `control_enabled` stays false).
2. Temperature/humidity logic (cooling, heating loss prevention, dehumidification) with hysteresis (band-width stickiness) and minimum dwell/transition intervals.
3. Outdoor conditions + safety gating (outside temp/RH, interlocks).
4. Manual override precedence (human overrides block automatic commands).
5. Command expiry, acknowledgment and result.
6. Fault handling + **hazard-dependent** fail-safe policy (e.g., high indoor temperature failure → fail toward cooling-vent-open; high indoor CO2 or extreme dehumidification rule → fail toward sensible default, NOT blind vent-close).
7. Vent decision propagation to the embedded comm layer (M3-F) via the command ledger.
8. Hardware interfaces remain disabled.

**Components:** `rules/rule3_dynamic.py` (advisory logic, kept) + new `services/vent_controller.py` (software-only controller, authoritative), `services/persistence.py` (vent decision history), `services/vent_simulation.py` (software-only simulator).

**Files (touched — future M3 branch):**
- `rules/rule3_dynamic.py` — advisory logic (kept; no real actuation)
- New: `services/vent_controller.py` (software-only)
- New: `services/vent_simulation.py` (software-only)
- `services/persistence.py` — vent decision history table
- `config/profiles_dynamic_draft.json` — vent settings (tunable, documented)

**Tests:**
- Vent hysteresis boundary tests (band-width stickiness)
- Vent anti-chatter / min-dwell-interval tests (dwell + min interval + transition gating)
- Vent expiration / ack / result-required tests
- Vent fault handling + hazard-dependent fail-safe tests (NOT blind vent-close; per-hazard safe state)
- Vent manual override precedence tests
- Vent simulation double-opt-in tests
- Full suite green

**Examples:**
- Greenhouse monitor with vent simulation → simulated vent decision (desired/reported state transition)
- Command expiry / ack / result chain
- Hazard-dependent fail-safe test (e.g., critical high indoor temp → fail-toward cooling vent; do NOT blindly close)

**Dependencies:** M3-B, M3-D (irrigation sharing Rule 4 state logic).

**Risk:** MEDIUM — vent logic is safety-adjacent; no actuation is a hard contract.

**DoD:**
- [ ] Vent controller exists, is software-only, and stays non-actuating
- [ ] Desired/reported state machine works
- [ ] Temperature/humidity logic + outdoor safety gating works
- [ ] Hysteresis + anti-chatter + min dwell/transition interval work
- [ ] Manual override precedence works
- [ ] Command expiry / ack / result contract works
- [ ] Hazard-dependent fail-safe policy implemented + tested (NOT blind vent-close)
- [ ] Vent decision propagation to embedded comm layer (M3-F)
- [ ] Hardware interfaces remain disabled
- [ ] Vent decision history persisted
- [ ] Full suite green
- [ ] Evidence manifest

**Evidence:** vent decision records, simulation output, full suite output.

---

## M3-F — Continuous embedded bidirectional communication simulation + feedback

**Objective (owner-approved, corrected 2026-11-22):** implement a **working SOFTWARE SIMULATION** of ongoing bidirectional communication — not a design document or an empty transport gate.

**Required behavior:**
- Periodic telemetry and heartbeat.
- Authenticated/scoped device identity design.
- Durable command/event ledger.
- Desired-vs-reported device states.
- Command IDs and idempotency.
- Acknowledgment and execution feedback.
- Retry, expiry and timeout.
- Duplicate and stale message rejection.
- Reconnect reconciliation.
- Watchdog and safe-state behavior.
- Manual overrides.
- Pump and vent integration.
- Tests for process restart and lost communication.

**Real hardware connectivity remains deferred** until a separately approved integration stage.

**Deliverables:**
1. MQTT/protocol selection — explicit, documented (e.g., MQTT 5.0 with TLS, device identity via mTLS); the transport gate is a working software simulation, NOT an empty skeleton.
2. Device identity / auth — TLS client cert per device, identity persisted in the store; authenticated/scoped (farm/plot binding per device).
3. Periodic telemetry + heartbeat (schema 1.0 extension; monotonic sequence + timestamps + monotonic freshness).
4. Durable command/event ledger (idempotent by command_id; scope-keyed; immutable on conflict).
5. Desired-vs-reported state machine — rule output (desired) vs device (reported) reconciled by a watchdog.
6. Command IDs / sequence / idempotency (duplicate command IDs return cached outcome; no double-execution).
7. Ack / retry / timeout (at-once semantics; no duplicate delivery).
8. Duplicate / late event handling (rejected with explicit error).
9. Stale-state rejection (>600s freshness window per existing contract).
10. Reconnect with explicit safe-state (explicit state reconciliation on reconnect).
11. Watchdog + **hazard-dependent** safe-state (NOT blindly stopping the pump or closing the vent — hazard-dependent).
12. Pump-on limits (duration, frequency) and vent limits (duration, frequency).
13. Manual override precedence (human override blocks automatic commands).
14. Durable history (event log).
15. Simulation adapter for commissioning (offline).
16. Tests for process restart and lost communication (heartbeat loss, reconnect, safe-state).

**Components:** `iot/adapters.py`, `iot/contracts.py` (extend), new `services/embedded_comm.py` (software-only authoritative controller), `services/command_ledger.py` (durable ledger), new `services/device_identity.py`, `services/persistence.py` (command/event tables), `api/unified_workflow.py` (wiring).

**Files (touched — future M3 branch):**
- `iot/adapters.py`, `iot/contracts.py` — extend telemetry layer
- New: `services/embedded_comm.py`, `services/command_ledger.py`, `services/device_identity.py`, `services/vent_limits.py`, `services/pump_limits.py`
- `services/persistence.py` — extend with command/event tables
- New test file: `tests/test_embedded_comm.py`

**Tests:**
- Heartbeat freshness/staleness (periodic telemetry)
- Device identity/auth gating
- Durable command/event ledger (idempotent, scope-keyed, immutable)
- Desired-vs-reported reconciliation
- Command IDs + idempotency (replayed command IDs return cached outcome)
- Ack / retry / timeout
- Duplicate / stale message rejection
- Reconnect reconciliation + safe-state on reconnect
- Watchdog + hazard-dependent safe-state (on heartbeat loss)
- Manual override precedence
- Pump-on / vent limits
- Pump + vent integration (desired-vs-reported across irrigation and vent)
- Process restart + lost communication tests (heartbeat loss, reconnect, safe-state recovery)
- Full suite green

**Examples:**
- Simulated ESP32 + backend → periodic telemetry + heartbeat + command outbox + ack
- Manual override blocks auto vent/pump
- Process restart test — heartbeat loss → watchdog → hazard-dependent safe-state → reconnect reconciliation

**Dependencies:** M3-B, M3-C, M3-D, M3-E (foundation, irrigation, vent).

**Risk:** HIGH — network, auth, durable state; a single failure of the safe-state contract is a system-level integrity event.

**DoD:**
- [ ] Periodic telemetry + heartbeat works
- [ ] Authenticated/scoped device identity design documented + implemented (mTLS or equivalent)
- [ ] Durable command/event ledger works (idempotent, scope-keyed, immutable)
- [ ] Desired-vs-reported state machine works
- [ ] Command IDs + idempotency work (duplicate command IDs return cached outcome)
- [ ] Ack / retry / timeout work
- [ ] Duplicate and stale message rejection works
- [ ] Reconnect reconciliation + safe-state works
- [ ] Watchdog + hazard-dependent safe-state works
- [ ] Manual override precedence works
- [ ] Pump-on / vent limits work
- [ ] Pump + vent integration works (desired-vs-reported across both)
- [ ] Process restart + lost communication tested
- [ ] Real hardware connectivity deferred (separate approved stage)
- [ ] Full suite green
- [ ] Evidence manifest

**Evidence:** command ledger records, heartbeat traces, simulation output, full suite output, process restart test traces.

---

## M3-G — Six-journey integration + acceptance

**Objective (owner-approved, corrected 2026-11-22):** re-run the six-journey acceptance under the M3 architecture; evidence manifest; acceptance report.

**Acceptance must exceed HTTP 200 checks.** Six successful HTTP responses establish route availability only — not full system integration.

**Required verification:**
- Correct components execute in all six journeys.
- Correct decision/advisory inputs are used.
- Unsupported inputs cannot influence decisions silently.
- Real model inference wherever artifacts are actually available.
- Missing-artifact and missing-dependency failure modes.
- Disease prediction → Rule5.
- Climate forecast → Rule3.
- Independent Rule4 in both environments.
- Optional NPK and soil-type scenarios.
- Pump and vent simulation lifecycle.
- Device disconnect/reconnect and fault recovery.
- Farm/plot isolation.
- Persistent state across restart.
- Safety properties and no physical actuation.
- Backward compatibility and M2 regression tests.

**Offline TestClient smoke captures remain supplemental evidence, not the sole acceptance criterion.**

**Deliverables:**
1. Six-journey capture re-run (post-M3-B/C/D/E/F) — supplemental evidence only.
2. Six-journey acceptance report (full response, executed/skipped sets, honesty contract).
3. Evidence manifest with SHA + environment + test count + artifacts.
4. Independent review checkpoint.

**Components:** `scripts/capture_six_journey_evidence.py`, journey contracts, acceptance report, real-model verification, restart tests, explicit blocker reports.

**Files (touched — future M3 branch):**
- `scripts/capture_six_journey_evidence.py` — refresh (supplemental)
- `docs/M3/M3_G_ACCEPTANCE_REPORT.md` (new)
- `docs/M3/M3_G_EVIDENCE_MANIFEST.json` (new)
- Optional: `tests/test_six_journey_contracts.py` — extend for NPK/soil-type/irrigation/vent/comm scenarios

**Tests:**
- Correct components execute in all six journeys
- Correct decision/advisory inputs used
- Unsupported inputs cannot influence decisions silently
- Real model inference where artifacts are actually available
- Missing-artifact and missing-dependency failure modes
- Disease prediction → Rule5 (real inference + advisory handoff)
- Climate forecast → Rule3 (real forecast, real advisory)
- Independent Rule4 in both environments (open field + greenhouse)
- Optional NPK and soil-type scenarios
- Pump and vent simulation lifecycle
- Device disconnect/reconnect and fault recovery
- Farm/plot isolation
- Persistent state across restart
- Safety properties and no physical actuation
- Backward compatibility and M2 regression tests
- Full suite (735 collected at baseline + new) — must stay green

**Examples:**
- Six journey capture output (supplemental)
- Real model inference per journey
- Restart test (persistent state across restart)

**Dependencies:** M3-B, M3-C, M3-D, M3-E, M3-F (all).

**Risk:** MEDIUM — journey regression risk; the acceptance report must be honest about what is NOT verified.

**DoD:**
- [ ] Correct components execute in all six journeys
- [ ] Correct decision/advisory inputs are used
- [ ] Unsupported inputs cannot influence decisions silently
- [ ] Real model inference wherever artifacts are actually available
- [ ] Missing-artifact and missing-dependency failure modes tested
- [ ] Disease prediction → Rule5 (real inference + advisory handoff) tested
- [ ] Climate forecast → Rule3 (real forecast + advisory) tested
- [ ] Independent Rule4 in both environments tested
- [ ] Optional NPK and soil-type scenarios tested
- [ ] Pump and vent simulation lifecycle tested
- [ ] Device disconnect/reconnect and fault recovery tested
- [ ] Farm/plot isolation tested
- [ ] Persistent state across restart tested
- [ ] Safety properties and no physical actuation tested
- [ ] Backward compatibility and M2 regression tests green
- [ ] Offline TestClient smoke captures remain supplemental evidence only
- [ ] Evidence manifest with SHA + env + test count
- [ ] Acceptance report written with honest unverified items explicitly marked
- [ ] Independent review checkpoint

**Evidence:** six-journey capture (supplemental), real-model inference logs, full suite output, restart test traces, disconnection/reconnect test traces, acceptance report with unverified items explicitly marked.

---

## Honest milestones / non-goals for M3 (owner-acknowledged)

- **No real actuation** at any M3 milestone — every milestone ends with
  `pump_on=false` and `requires_external_safety_interlocks=true`, and
  all hardware interfaces remain disabled.
- **No agronomic certification** at any M3 milestone — all thresholds remain
  provisional unless an owner-approved verification process is completed.
- **No production deployment** until an owner-signed release gate is passed.
- **No retraining or replacement of scientific artifacts** — disease models remain research-only labeled.
- **Real hardware connectivity** deferred to a separately approved integration stage.
- **M3-A is audit/docs only** — no M3-B implementation is permitted in this
  milestone.
