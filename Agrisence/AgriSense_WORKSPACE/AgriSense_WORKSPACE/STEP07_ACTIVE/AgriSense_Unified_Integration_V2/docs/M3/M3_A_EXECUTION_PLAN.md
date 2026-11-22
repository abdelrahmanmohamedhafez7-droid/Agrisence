# M3-A — M3-B → M3-G Execution Plan (Dependency-ordered)

**Baseline:** `a7393fb` (M2 evidence commit; code `5124748`; see acceptance report section 11 for run-by-run test logs)
**Date:** 2026-11-22 (UTC)
**Status:** PLANNED — NOT STARTED. M3-A is audit/docs only; no production
code will be changed in this milestone. This plan exists so M3-B through G are
scoped and ordered for owner review.

**Milestones (owner-approved):**

- **M3-B** — Disease/climate/rules + light integration (no NPK/soil-type,
  no irrigation/vent/embedded expansion).
- **M3-C** — NPK + soil-type requirements.
- **M3-D** — Irrigation both environments + pump simulation.
- **M3-E** — Vent logic + simulation.
- **M3-F** — Continuous embedded bidirectional communication simulation +
  desired-vs-reported state.
- **M3-G** — Six-journey integration + acceptance.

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

**Objective:** make the climate pipeline (tomato/cucumber) fully loadable in
the deployment environment; verify disease models; wire Rule 3/4/5 sim paths
behind explicit gates; keep Rule 1/2 M2 behavior unchanged.

**Deliverables:**
1. Tomato climate model fully loadable in the target deployment environment
   (TensorFlow / Keras 3 with `KERAS_BACKEND=torch` fallback); deployment
   policy documented (`persistence_fallback` retained unless retraining
   demonstrated).
2. Cucumber climate model verified loadable in the deployment environment.
3. Tomato + cucumber disease models verified loadable in the target
   environment (ultralytics + full opencv).
4. Rule 3/Rule 4 simulated paths explicitly gated and documented; no silent
   actuation.
5. Light integration between disease inference and Rule 5 advisory.
6. Documentation: deployment notes for catboost/gru/lightgbm/xgboost/efficientnet/yolo.

**Components:** `models/prediction_pipeline.py`, `models/cucumber_prediction_pipeline.py`, `models/model_manager.py`, `models/model_adapters.py`, `agrisense/adapters.py`, `agrisense/registry.py`, `rules/rule3_dynamic.py`, `rules/rule4_dynamic.py`, `services/rule4_simulation.py`, `services/integration_dependency_gate.py`.

**Files (touched):**
- `config/model_config.json` — deployment notes (NOT threshold values)
- `requirements*.txt` — confirmed deployment pins (no changes to locked contract)
- Optional: tests for the climate model load path in the deployment environment

**Tests:**
- `tests/test_cucumber_prediction_pipeline.py` (already covering real load)
- New: tomato climate pipeline load test with Keras/torch backend (skipped when unavailable)
- Full suite (735 tests collected at baseline; re-counted each milestone) — must stay green

**Examples:**
- Tomato climate `predict()` end-to-end (with mocked or real Keras/torch).
- Cucumber disease `predict()` via HTTP `/api/v1/disease/predict`.
- Tomato disease `predict()` via HTTP.

**Dependencies:** none (foundation).

**Risk:** MEDIUM — training reproducibility. The persistence_fallback means
the catboost forecast is retained for diagnostics only. New failure modes
must fail closed.

**DoD (definition of done):**
- [ ] Tomato climate model loads (catboost + GRU via Keras/torch backend) in target environment
- [ ] Cucumber disease model loads via HTTP in target environment
- [ ] Tomato disease model loads via HTTP
- [ ] Tomato climate prediction runs (with caveat that temperature = persistence fallback)
- [ ] Rule 3/4 simulation paths continue to never actuate
- [ ] Full suite green
- [ ] Evidence manifest with environment + SHA + test count

**Evidence:** load logs, HTTP smoke results, environment manifest, test output.

---

## M3-C — NPK + soil-type requirements

**Objective:** honor owner-approved optional requirements:
- **A. Optional NPK participation** — optional; validate independence/method/units/quality; bounded defensible influence only (never a fertilizer dose); no invented thresholds.
- **B. Optional soil type** — optional; texture-specific criteria; water retention/moisture; no arbitrary penalties; texture ≠ medium.

**Deliverables:**
1. Rule 1 NPK normalization + independent-vs-EC-derived-placeholder distinction
   (already implemented; extend to Rule 2 as advisory informational-only).
2. Rule 2 NPK informational-only context (no score, no fertilizer dose).
3. Soil-type as recorded context (NEVER compared against a fabricated criterion);
   texture-specific narrative (NOT a score).
4. Documentation: owner-approved decisions on what NPK/soil-type MAY influence (bounded, informational, no dosing).

**Components:** `rules/rule1_soil_analysis.py`, `rules/rule2_crop_suitability.py`, `rules/rule2_comprehensive.py`, `config/profiles_dynamic_draft.json` (advisory fields only), `services/preplanting_service.py`.

**Files (touched):**
- `rules/rule2_crop_suitability.py` — informational NPK/soil-type fields
- `rules/rule2_comprehensive.py` — informational fields
- `config/profiles_dynamic_draft.json` — optional per-crop NPK/soil-type metadata (advisory only)

**Tests:**
- NPK informational-only contract (EC-derived placeholder must NOT score)
- Soil-type recorded-but-not-scored contract
- Full suite green

**Examples:**
- `analyze_soil` with `npk_mode=independent_sensor` → informational only
- `evaluate_crops` with soil_type supplied → advisory context, no score

**Dependencies:** M3-B (foundation + CI green).

**Risk:** LOW — advisory-only; no invented thresholds.

**DoD:**
- [ ] NPK independent vs EC-derived placeholder is reported distinctly
- [ ] NPK is informational-only (never a fertilizer dose)
- [ ] Soil type recorded, never scored
- [ ] Texture vs medium distinguished in documentation
- [ ] Full suite green
- [ ] Evidence manifest

**Evidence:** advisory output records, test outputs.

---

## M3-D — Irrigation both environments + pump simulation

**Objective:** make Rule 4 usable in BOTH environments (open field + greenhouse), add pump simulation, keep no actuation.

**Open-field gap today:** `open_field_advice` exists but is not wired into the
workflow. Journey 3 (open field monitor) does NOT execute `rule4_irrigation`.

**Deliverables:**
1. Open-field irrigation evaluation wired into monitor journey (FAO-style
   estimate, advisory only).
2. Pump simulation — software-only simulation path for the dose cycle
   (dry-run, tank-level, flow-feedback simulation).
3. Pump simulation is advisory + never actuate.
4. Open-field + greenhouse Rule 4 paths documented.

**Components:** `rules/rule4_dynamic.py`, `services/rule4_simulation.py`, `api/unified_workflow.py`, `services/persistence.py`.

**Files (touched):**
- `api/unified_workflow.py` — open-field irrigation branch (advisory)
- `rules/rule4_dynamic.py` — open-field path update (if needed)
- `services/rule4_simulation.py` — pump simulation additions
- `config/irrigation_simulation_thresholds.json` — already exists; extend if needed

**Tests:**
- Open-field monitor journey executes `rule4_irrigation` (FAO estimate)
- Pump simulation double-opt-in
- Full suite green

**Examples:**
- Open-field monitor journey with moisture/tank inputs → FAO estimate
- Greenhouse monitor journey with pump simulation → simulated irrigation decision

**Dependencies:** M3-B, M3-C (NPK/soil-type as advisory inputs).

**Risk:** MEDIUM — irrigation logic; no actuation is a hard contract.

**DoD:**
- [ ] Open-field Rule 4 wired into monitor journey
- [ ] Pump simulation works for greenhouse AND open field
- [ ] Pump simulation never claims proof-of-delivery
- [ ] Full suite green
- [ ] Evidence manifest

**Evidence:** journey capture, simulation output records, test outputs.

---

## M3-E — Vent logic + simulation

**Objective:** close the Rule 3 vent-decision gap — hysteresis/anti-chatter, expiration/ack, failsafe — with simulation; never actuate.

**Deliverables:**
1. Vent decision logic with hysteresis (band-width), anti-chatter (dwell +
   min interval), expiration, acknowledgment, interlocks, failsafe, manual
   override precedence.
2. Vent simulation (software-only) — no physical vent movement.
3. Vent decision record persisted (dead-man / watchdog safe state).

**Components:** `rules/rule3_dynamic.py`, `services/persistence.py` (new vent
decision history), `api/unified_workflow.py`, new vent simulation adapter.

**Files (touched):**
- `rules/rule3_dynamic.py` — vent decision expansion (hysteresis, expiration, ack, interlocks)
- `services/persistence.py` — vent decision history table
- New: `services/vent_simulation.py` (software-only)
- `config/profiles_dynamic_draft.json` — vent settings (tunable, documented)

**Tests:**
- Vent hysteresis boundary tests
- Vent anti-chatter / min-interval tests
- Vent expiration / ack tests
- Vent failsafe / safe-state tests
- Vent simulation double-opt-in tests
- Full suite green

**Examples:**
- Greenhouse monitor with vent simulation → simulated vent decision
- Vent decision persisted to event log

**Dependencies:** M3-B, M3-D (irrigation sharing Rule 4 state logic).

**Risk:** MEDIUM — vent logic; no actuation is a hard contract.

**DoD:**
- [ ] Vent hysteresis/anti-chatter works
- [ ] Vent expiration/ack contract present
- [ ] Vent failsafe + safe-state documented + implemented
- [ ] Vent simulation exists + never claims physical movement
- [ ] Vent decision history persisted
- [ ] Full suite green
- [ ] Evidence manifest

**Evidence:** vent decision records, simulation output, full suite output.

---

## M3-F — Continuous embedded bidirectional communication simulation + feedback

**Objective:** the continuous bidirectional embedded control layer that the
owner explicitly approved — MQTT/protocol, device identity/auth, desired-vs-reported
state, command IDs/sequence, ack/retry/timeout, dup/late handling, stale rejection,
reconnect, watchdog/safe-state, pump-on limits, vent limits, manual override precedence,
durable history, simulation adapter.

**Deliverables:**
1. MQTT/protocol selection — explicit (e.g., MQTT 5.0 with TLS, device identity
   via mTLS) documented; no unverified implementation.
2. Device identity / auth — TLS client cert per device, identity persisted in
   the store.
3. Scope — farm/plot binding per device (not an auth boundary).
4. Cadence / timestamps — heartbeats + timestamp schema (existing `iot/contracts.py`).
5. Desired-vs-reported state machine — rule output (desired) vs device (reported).
6. Command IDs / sequence / idempotency.
7. Ack / retry / timeout (delivery guarantee — at-once semantics).
8. Duplicate / late event handling (existing pattern, extended).
9. Stale-state rejection (>600s per existing contract).
10. Reconnect with explicit safe-state.
11. Watchdog + safe-state on heartbeat loss.
12. Pump-on limits (duration, frequency).
13. Vent limits (duration, frequency).
14. Manual override precedence (a human override blocks automatic commands).
15. Durable history (event log).
16. Simulation adapter for commissioning (offline).

**Components:** `iot/adapters.py`, `iot/contracts.py` (extend), new
`services/embedded_comm.py`, `services/command_ledger.py`, new
`services/device_identity.py`, `services/persistence.py` (command/event tables),
`api/unified_workflow.py` (wiring).

**Files (touched):**
- `iot/adapters.py`, `iot/contracts.py` — extend telemetry layer
- New: `services/embedded_comm.py`, `services/command_ledger.py`, `services/device_identity.py`, `services/vent_limits.py`, `services/pump_limits.py`
- `services/persistence.py` — extend with command/event tables

**Tests:**
- Heartbeat freshness/staleness
- Reconnect safe-state
- Ack/retry/timeout
- Desired-vs-reported reconciliation
- Stale-event rejection
- Manual override precedence
- Pump-on / vent limits
- Full suite green

**Examples:**
- Simulated ESP32 + backend → simulated command outbox + ack
- Manual override blocks auto vent/pump

**Dependencies:** M3-B, M3-C, M3-D, M3-E (foundation, irrigation, vent).

**Risk:** HIGH — network, auth, durable state; a single failure of the
safe-state contract is a system-level integrity event.

**DoD:**
- [ ] MQTT/protocol documented and empty-but-correct implementation gate
- [ ] Device identity + auth design documented (mTLS or equivalent)
- [ ] Desired-vs-reported state machine implemented + tested
- [ ] Command ledger durable + idempotent + scoped
- [ ] Ack/retry/timeout implemented
- [ ] Stale rejection + dup/late handling implemented
- [ ] Watchdog + safe-state documented + implemented
- [ ] Pump-on/vent limits documented
- [ ] Manual override precedence documented + implemented
- [ ] Simulation adapter for commissioning
- [ ] Full suite green
- [ ] Evidence manifest

**Evidence:** command ledger records, heartbeat traces, simulation output, full suite output.

---

## M3-G — Six-journey integration + acceptance

**Objective:** re-run the six-journey acceptance under the M3 architecture;
evidence manifest; acceptance report.

**Deliverables:**
1. Six-journey capture re-run (post-M3-B/C/D/E/F).
2. Six-journey acceptance report (full response, executed/skipped sets,
   honesty contract).
3. Evidence manifest with SHA + environment + test count + artifacts.
4. Independent review checkpoint.

**Components:** `scripts/capture_six_journey_evidence.py`, journey contracts,
acceptance report.

**Files (touched):**
- `scripts/capture_six_journey_evidence.py` — refresh
- `docs/M3/M3_G_ACCEPTANCE_REPORT.md` (new)
- `docs/M3/M3_G_EVIDENCE_MANIFEST.json` (new)

**Tests:**
- Six-journey capture (all 200s) + journey contracts tests
- Full suite (735 collected at baseline + new) — must stay green

**Examples:**
- Six journey capture output

**Dependencies:** M3-B, M3-C, M3-D, M3-E, M3-F (all).

**Risk:** MEDIUM — journey regression risk; the acceptance report must be honest about what is NOT verified.

**DoD:**
- [ ] Six journey capture re-run, all 6/6 HTTP 200
- [ ] Executed/skipped sets per journey documented
- [ ] Journey contract tests green
- [ ] Evidence manifest with SHA + env + test count
- [ ] Acceptance report written
- [ ] Independent review checkpoint

**Evidence:** six-journey capture, full suite output, acceptance report with
unverified items explicitly marked.

---

## Honest milestones / non-goals for M3 (owner-acknowledged)

- **No real actuation** at any M3 milestone — every milestone ends with
  `pump_on=false` and `requires_external_safety_interlocks=true`.
- **No agronomic certification** at any M3 milestone — all thresholds remain
  provisional unless an owner-approved verification process is completed.
- **No production deployment** until an owner-signed release gate is passed.
