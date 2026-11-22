# M3-A — Acceptance Report

**Baseline:** `a7393fb` (M2 evidence commit; code `5124748`; see section 11 for test-run-by-run results)
**Date:** 2026-11-22 (UTC)
**Branch:** `arena/m3-a-audit` (docs/evidence only; no production code changed)
**Scope:** M3-A audit (Owner-approved): full repo audit, AI/rules/journeys/state/embedded/plan, 7 docs + evidence manifest.
**Status:** M3-A in progress; this is the **stop-at-checkpoint** report. No M3-B implementation begins.

---

## 1. Verified state at baseline

| Check | Result |
|---|---|
| Repo | `abdelrahmanmohamedhafez7-droid/Agrisence` |
| Local branch | `arena/m3-a-audit` (docs-only branch, created from `a7393fb`) |
| HEAD (audit branch) | Docs-only branch; exact head SHA is in PR #2 (draft) body — not pre-baked in-document |
| Code SHA at this baseline | `51247481abc37719d0bb2b9b4f6c46141b2a4c39` |
| PR #1 | **OPEN unmerged** (head `a7393fb`, base `d80f903`) |
| Byte-identity vs accepted M2 evidence | **1042 files, 0 mismatches, 0 extras, 0 missing** |
| Test run A (baseline `a7393fb`, pre-install) | `735 passed, 1 warning in 16.21s` — 735 collected |
| Test run B (after installing ultralytics 8.4.192 + opencv-python-headless 5.1.0.95) | `734 passed, 1 skipped, 1 warning in 13.02s` — one test now skips deliberately because ultralytics IS installed |
| Test run C (final, at audit branch HEAD `7a506f3`) | `734 passed, 1 skipped, 1 warning in 18.01s` (logged to `/tmp/m3_final_test_run.log`) — docs-only corrections committed afterwards; no code changed, and no test re-run is claimed here |
| All runs: 6 journey captures | `6/6 journeys HTTP 200` (offline TestClient) |
| Disease model load | Tomato: **verified** (real inference). Cucumber: **verified** after installing `ultralytics==8.4.192` + `opencv-python-headless` (audit-local only) |
| Climate AI load | Tomato: CatBoost **verified** (120 features). GRU/Keras: **cannot load** (no TensorFlow, no Keras). Cucumber: **verified** (lightgbm/xgboost/native ExtraTrees, predicted 20.13°C / 82.53%RH on fixture readings) |
| Repo state | No production code modified. Only docs/M3/ added. |

---

## 2. AI models — loadability

| Model | Status | Verified |
|---|---|---|
| Tomato climate (CatBoost) | Loaded, 120 features, policy persistence_fallback | ✅ |
| Tomato climate (Keras/GRU) | **Cannot load** (no TensorFlow, no Keras) | ❌ |
| Cucumber climate (LightGBM/XGBoost/ExtraTrees) | Loaded + predicting (122 features) | ✅ |
| Tomato disease (EfficientNet-B0) | Loaded + predicting (real inference, 10 classes) | ✅ |
| Cucumber disease (EfficientNet-B0 + YOLO11n) | Loaded + predicting (6 classes) after audit-local ultralytics+opencv-headless | ✅ (with caveat) |
| Evidence | torch 2.15.0, lightgbm 4.7.0, xgboost 3.2.0, catboost 1.2.10 | — |

**Honest caveat:** the cucumber disease load was verified with `opencv-python-headless` (the target deployment requires full `opencv-python` per `cultrancy` — this is an audit-only install, NOT in repo). The cucumber `test_missing_ultralytics_never_silent_classifier_fallback` test correctly skips when ultralytics is present.

**Temperature forecast policy (unchanged since M2):**
`persistence_fallback` — the CatBoost forecast is retained for diagnostics only; `Predicted_Tair` = `Current_Tair`. Retain until retraining on a representative dataset.

**CatBoost / GRU reality (independent-review correction, 2026-11-22):**
- The CatBoost temperature output is **diagnostics-only** under `persistence_fallback` — it is **not** a validated future temperature forecast.
- The tomato **GRU/Keras humidity path was NOT loaded** in this environment (no TensorFlow, no Keras). Contract-level testing is in place, but **mocks prove contracts, not loadability**.
- M3-B (corrected plan): a real loading + inference attempt is planned in a suitable isolated environment with documented dependencies. If dependencies remain unavailable, the blocker is reported explicitly and a reproducible acceptance path is defined. **No silent retraining or replacement of scientific artifacts.** Disease models remain research-only labeled.

---

## 3. Rules 1–5 — status

| Rule | Status |
|---|---|
| Rule 1 soil analysis | IMPLEMENTED_AND_TESTED |
| Rule 2 crop suitability | IMPLEMENTED_AND_TESTED (M2 behavior unchanged) |
| Rule 3 greenhouse control | IMPLEMENTED_AND_TESTED (advisory; no actuation; no hysteresis/anti-chatter beyond min interval; no expiration/ack/interlocks/failsafe; no manual override precedence) |
| Rule 4 irrigation | IMPLEMENTED_AND_TESTED (greenhouse: verified-threshold-blocked production; simulation: double opt-in; open-field: FAO-style advisory but NOT wired into workflow) |
| Rule 5 disease guidance | IMPLEMENTED_AND_TESTED (advisory only; specialist confirmation pending; nonchemical; no severity detection) |

**Rule 3 vs Rule 4 independence at runtime:** verified — Rule 4 runs independently of Rule 3 and the climate model (workflow graph edge: `rule3 → climate_model` only; Rule 4 has no upstream rule). Confirmed by journey capture: greenhouse monitor journey executes `rule4_team_irrigation` while `climate_model`/`rule3` are skipped.

**Rule 5 never triggers actuation:** verified — disease guidance emits advisory-only; no actuation commands; no treatment; humidity-associated handoff emits `advisory_review_only` with `actuator_request_generated: false`.

---

## 4. Six-journey summary

| # | Journey | Status | Executed | Skipped |
|---|---|---|---|---|
| 1 | open_field · plant_selected_crop | 200, `partial_assessment` | rule1 + rule2 | rule3, rule4, disease, rule5 |
| 2 | open_field · recommend_crop | 200, `partial_assessment` | rule1 + rule2 | rule3, rule4, disease, rule5 |
| 3 | open_field · monitor_existing_crop | 200, `monitoring_partial_without_image` | rule1 | greenhouse climate, rule3, rule4, disease, rule5 |
| 4 | greenhouse · plant_selected_crop | 200, `partial_assessment` | rule1 + rule2 | rule3, rule4, disease, rule5 |
| 5 | greenhouse · recommend_crop | 200, `partial_assessment` | rule1 + rule2 | rule3, rule4, disease, rule5 |
| 6 | greenhouse · monitor_existing_crop | 200, `monitoring_partial_without_image` | rule1 + rule4 (simulation) | climate, rule3, disease, rule5 |

**Journey capture details:**
- Journey 3 (Open Field — monitor): confirmed-dose + persisted-state steps 200 OK (trusted token). No independent irrigation path in open field by design.
- Journey 6 (Greenhouse — monitor): confirmed-dose (200 OK, trusted token), independent Rule 4 simulation (`irrigate_recommended`, dose 80.0 ml, `pump_on=false`, `requires_external_safety_interlocks=true`, threshold_status `provisional_simulation`).

**Journey contract verification:**
- Pre-planting scenarios NEVER run climate/control/disease (enforced by graph + validator).
- Monitoring NEVER re-runs Rule 2 (enforced by graph).
- Open-field NEVER invokes greenhouse nodes (enforced by validator).
- Greenhouse pre-planting NEVER invokes climate/rule3/rule4/disease (enforced by validator).

**M3-G acceptance correction (2026-11-22, independent review):** Six successful HTTP responses establish route availability only — they do **not** constitute full-system integration. M3-G acceptance must **exceed** HTTP 200 checks: correct components execute in all six journeys; correct decision/advisory inputs are used; unsupported inputs cannot silently influence decisions; real model inference wherever artifacts are actually available; missing-artifact and missing-dependency failure modes; disease prediction → Rule5; climate forecast → Rule3; independent Rule4 in both environments; optional NPK and soil-type scenarios; pump and vent simulation lifecycle; device disconnect/reconnect and fault recovery; farm/plot isolation; persistent state across restart; safety properties and no physical actuation; backward compatibility and M2 regression tests. Offline TestClient smoke captures remain **supplemental evidence only**.

---

## 5. Embedded / simulation capabilities

| Capability | Status |
|---|---|
| Telemetry contract (v1.0) | IMPLEMENTED_AND_TESTED (offline) |
| Production ESP32 adapter (disabled) | IMPLEMENTED_AND_TESTED (never transmits) |
| Simulation ESP32 adapter | IMPLEMENTED_AND_TESTED (heartbeat/seq/timestamp; not wired into API) |
| Rule 3 vent logic | IMPLEMENTED_AND_TESTED (advisory, never actuates; no hysteresis/expiration/ack/failsafe/manual override) |
| Rule 4 irrigation (greenhouse) | IMPLEMENTED_AND_TESTED (verified-threshold-blocked; simulation double-opt-in) |
| Rule 4 irrigation (open field) | PARTIAL — FAO-style advisory-only; NOT wired into workflow |
| Six-journey TestClient capture | IMPLEMENTED_AND_TESTED |
| Vent simulation | NOT_IMPLEMENTED |
| Continuous bidirectional comms | NOT_IMPLEMENTED (no MQTT, no command ledger, no desired-vs-reported state, no watchdog, no manual override, no durable history) |

---

## 6. Open-field irrigation gaps

- **Not wired into the workflow:** `open_field_advice` exists in `rules/rule4_dynamic.py` but is never invoked by the unified workflow.
- **No dose cycle:** FAO-style estimate only; no daily/cycle limits, no flow feedback, no tank interlock.
- **No independent irrigation path:** journey 3 (open-field monitor) executes `rule4_irrigation` as `skipped`.
- **No live flow meter or tank telemetry** in open field.

**M3-D corrected target architecture (owner-approved 2026-11-22):** a **common Rule4-based irrigation decision architecture** usable in BOTH environments (greenhouse + open field) — not a standalone FAO-style estimate. Design includes: independence from successful climate-model execution; validated soil moisture/methods/crop-stage context; water-source abstraction (tank / network / supported alternative) with tank interlocks only when applicable; last irrigation + authoritative persisted state; maximum dose / duration / daily-cycle limits + wait times; flow feedback + delivery confirmation when available; weather and rain effects only with appropriate evidence and validated rules; pump simulation with actual software state transitions; command acknowledgment and confirmation concepts; explicit distinction among recommendation / simulated command / receipt / execution / verified delivery; no physical actuation. The existing confirmed-dose ledger records an accepted dose — it is **not** proof that a future pump was physically controlled.

---

## 7. Vent control gaps

| Gap | Honest status |
|---|---|
| Hysteresis / anti-chatter | Only min-state-change interval (300s default); no band-width stickiness; no dwell |
| Expiration / action timeout | **Missing** |
| Acknowledgment / receipt | **Missing** |
| Interlocks (independent safety) | **Missing** |
| Failsafe / safe-state | **Missing** |
| Manual override precedence | **Missing** |
| Vent limits (max-on-time, min-off-time) | **Missing** |
| `control_enabled` never configured true | **Confirmed** — every action `executable=false` |

**M3-E corrected target (owner-approved 2026-11-22):** a testable **software-only vent controller** — not only advisory wording: desired open/closed state; simulated reported state; temperature and humidity logic; outdoor conditions + safety gating; hysteresis; minimum dwell/transition intervals; anti-chatter; manual override precedence; command expiry, acknowledgment and result; fault handling + **hazard-dependent** safe-state policy (NOT always-closing the vent on fault); all hardware interfaces stay disabled.

---

## 8. Continuous embedded comms requirements (M3-F, NOT YET IMPLEMENTED)

**Required for M3-F — owner-approved 2026-11-22 correction (working software simulation):**
- Periodic telemetry + heartbeat.
- Authenticated/scoped device identity design (e.g. MQTT 5.0 with TLS, mTLS device identity, farm/plot binding).
- Durable command/event ledger — idempotent by command_id; scope-keyed; immutable on conflict.
- Desired-vs-reported device state machine — rule output (desired) vs device (reported), reconciled by a watchdog.
- Command IDs + idempotency — duplicate command IDs return the cached outcome; no double-execution.
- Ack + execution feedback (retry, expiry, timeout).
- Duplicate + stale message rejection; stale-state rejection (>600s freshness window).
- Reconnect reconciliation + explicit safe-state on reconnect.
- Watchdog + **hazard-dependent** safe-state (NOT blindly stopping the pump or closing the vent).
- Manual override precedence (human override blocks automatic commands).
- Pump + vent integration (desired-vs-reported across both).
- Tests for process restart and lost communication (heartbeat loss, reconnect, safe-state recovery).
- Simulation adapter for commissioning (offline).
- **Real hardware connectivity remains deferred** until a separately approved integration stage.

---

## 9. NPK / soil-type requirements (owner-approved optional)

**A. Optional NPK participation (M3-C — owner-approved 2026-11-22 correction):**
- NPK inputs remain **optional**. Missing NPK must **never** prevent ordinary crop evaluation.
- Unverified, EC-derived, device-reported-unverified or incompatible measurements must **never** affect a decision.
- Valid independent NPK measurements MAY participate in a **scientifically defensible nutritional assessment** when measurement method, units, crop-stage applicability and evidence-backed criteria are available.
- A bounded effect on the appropriate recommendation/assessment may be implemented **only** where scientifically justified.
- **No** invented numerical weights, thresholds, nutrient adequacy or fertilizer doses.
- Nutritional assessment is distinguished from pre-planting crop suitability (Rule 2 remains soil + weather + observations).
- Where criteria are unavailable, the research gap is documented — not a fabricated decision effect.

**B. Optional soil type (M3-C — owner-approved 2026-11-22 correction):**
- Soil type is **optional**. If absent, existing workflows continue normally.
- If present and valid, use defensible texture-specific interpretations where supported (moisture interpretation, water-holding behavior, crop/root-zone requirements).
- **No** arbitrary suitability penalties or bonuses.
- Distinguish soil type/texture from growing medium.
- Counterfactual tests must prove when the optional field genuinely changes an eligible assessment.
- Where criteria are unavailable, report advisory-only behavior and the research limitation honestly.

---

## 10. Continuity gaps

- **Buffer not durable across restart** (in-memory six-reading sequence)
- **No planting/lifecycle record** (selection-start and existing-crop-start)
- **No climate-history record** (prior evaluations not persisted)
- **No vent decision history** (vent actions are request-scoped)
- **No desired-vs-reported state record** (bidirectional layer absent)
- **No NPK/soil-type durable record** (Rule 1 normalizes but does not persist)
- **No disease-decision history** (request-scoped only)

---

## 11. Tests run (reported run-by-run, original logs)

### 11.1 Run A — baseline `a7393fb` (before any ultralytics install)
Command: `pytest tests tests_disease -q`
Log: `735 passed, 1 warning in 16.21s` (735 collected)
Note: 1 warning = `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`

### 11.2 Run B — after installing `ultralytics==8.4.192` + `opencv-python-headless==5.1.0.95` (audit-local venv)
Command: `pytest tests tests_disease -q`
Log: `734 passed, 1 skipped, 1 warning in 13.02s`
Skip detail: `tests_disease/test_integration_contracts.py:181` (`test_missing_ultralytics_never_silent_classifier_fallback`) — skipped by design when ultralytics is present; the suite verifies the missing-ultralytics failure mode only when the dependency is ABSENT.
Note: 1 warning = same StarletteDeprecationWarning.

### 11.3 Run C — final at the audit branch HEAD (`7a506f3`, pre-correction)
Docs-only review corrections were committed after this run; no code was changed, so no re-run is claimed (stated honestly, not implied).
Command: `pytest tests tests_disease -q`
Log: `734 passed, 1 skipped, 1 warning in 18.01s` (captured to `/tmp/m3_final_test_run.log`)
Skip detail: same as Run B.

### 11.4 AI model / journey verification (post-install environment)
- Tomato disease end-to-end (real inference): ✅ `Septoria_leaf_spot`, confidence 0.346
- Cucumber disease end-to-end (real inference): ✅ `Bacterial_Wilt`, confidence 0.3942
- Cucumber climate end-to-end (real prediction): ✅ `Predicted_Tair=20.13`, `Predicted_Rhair=82.53` (fixture readings)
- Tomato climate CatBoost load: ✅ 120 features
- Six-journey capture: ✅ 6/6 HTTP 200 (`scripts/capture_six_journey_evidence.py`; summary in `m3_a_journey_capture_summary.json`)

**Honesty note:** Runs A/B/C reflect different environments (ultralytics present in B and C), not a code difference — the audit branch adds only docs/M3/ files on top of `a7393fb` (verified below in section 15). The skip in Run B/C is by-design, not a regression.

---

## 12. Documentation created

All under `docs/M3/`:

1. `M3_A_COMPONENT_INVENTORY.md` — inventory with verification categories
2. `M3_A_SIX_JOURNEY_MATRIX.md` — 2 environments × 3 journeys
3. `M3_A_AI_AND_RULE_DEPENDENCIES.md` — AI + Rules 1–5 deep audit
4. `M3_A_EMBEDDED_CONTROL_ARCHITECTURE.md` — embedded/sim capabilities
5. `M3_A_DATA_AND_STATE_CONTINUITY.md` — state continuity
6. `M3_A_EXECUTION_PLAN.md` — M3-B→G dependency-ordered plan
7. `M3_A_ACCEPTANCE_REPORT.md` — this file
8. `m3_a_journey_capture_summary.json` — journey capture summary (6 journeys)

---

## 13. M3-B → M3-G order

```
M3-B (disease/climate/rules + light integration)
   │
   ├─► M3-C (NPK + soil type optional)
   │
   ├─► M3-D (irrigation both environments + pump sim)
   │
   ├─► M3-E (vent logic + sim)
   │
   └─► M3-F (continuous embedded comms sim + feedback)
            ▲
   M3-C ────┤
   M3-D ────┤
   M3-E ────┘
            │
            ▼
        M3-G (six-journey integration + acceptance)
```

**Dependency summary:** M3-B → (C, D, E) → F → G.

**M2 preservation (owner-approved 2026-11-22 correction):** the accepted M2 baseline branch (`arena/38ada4cb-agrisence`) and M2 PR #1 are never modified; historical M2 evidence (`M2_verification/`, the M2 closeout chain) is never rewritten. Future M3 feature branches **may** modify existing source files inherited from M2 where necessary to implement an owner-approved new behavior — every such change requires focused tests, full regression checks, a versioned behavior/evidence record and an explicit scope note identifying any accepted-baseline behavior intentionally changed. Optional fields absent (e.g. NPK, soil type) must preserve the accepted baseline behavior.

---

## 14. Unresolved decisions / owner follow-ups

1. **Tomato climate CatBoost temperature forecast:** `persistence_fallback` retained — diagnostics-only, **not** a validated future temperature forecast. Owner must commission retraining on a representative dataset (or formally retain diagnostics-only) — no silent retraining or artifact replacement.
2. **Cucumber disease release status:** external validation pending. Owner must decide whether to keep `development_only_external_validation_pending` or commission external validation.
3. **Tomato disease release status:** validation blocked. Owner must decide whether to unblock scientific validation.
4. **Tomato GRU/Keras humidity path (independent-review correction, 2026-11-22):** NOT loaded in the M3-A environment. M3-B must plan a real loading + inference attempt in a suitable isolated environment with documented dependencies; if dependencies remain unavailable, report the blocker explicitly and define a reproducible acceptance path. **Mocks do not prove loadability.** (Replaces prior "informational-only" framing.)
5. **NPK independent-measurement policy:** RESOLVED — owner-approved 2026-11-22 correction: optional; missing NPK never blocks evaluation; unverified/EC-derived/incompatible never affects a decision; valid independent NPK MAY participate in a scientifically defensible nutrition assessment when method/units/crop-stage applicability and evidence-backed criteria are available; bounded effect only; nutrition assessment distinguished from pre-planting crop suitability. Actual measurement-verification policy remains an open research gap.
6. **Soil-type:** RESOLVED — owner-approved 2026-11-22 correction: optional; texture-specific advisory where supported; no arbitrary penalties; counterfactual tests required; advisory-only where criteria unavailable; texture distinguished from growing medium.
7. **Open-field irrigation:** RESOLVED — owner-approved 2026-11-22 correction: common Rule4-based irrigation decision architecture for BOTH environments (not a standalone FAO-style estimate), with water-source abstraction, authoritative persisted state, limits/wait times, flow feedback/delivery confirmation, weather/rain evidence requirements, pump simulation with actual state transitions, explicit recommendation/command/receipt/execution/delivery distinction, and no physical actuation.
8. **Vent priorities:** RESOLVED — owner-approved 2026-11-22 correction: testable software-only vent controller (desired/reported state, temp/humidity logic, outdoor safety gating, hysteresis, dwell/transition intervals, anti-chatter, manual override precedence, command expiry/ack/result, fault handling + hazard-dependent safe-state, hardware disabled).
9. **Continuous embedded comms:** RESOLVED — owner-approved 2026-11-22 correction: working SOFTWARE SIMULATION of ongoing bidirectional communication (periodic telemetry/heartbeat, authenticated/scoped identity, durable command/event ledger, desired-vs-reported states, idempotency, ack/retry/expiry/timeout, dup/stale rejection, reconnect reconciliation, watchdog + hazard-dependent safe-state, manual overrides, pump/vent integration, restart + lost-communication tests). Real hardware deferred to a separately approved integration stage.
10. **Confirmation of "M3-B→G" gate:** M3-A is audit/docs only; M3-B only after final owner review of this report.

---

## 15. Evidence manifest

**Documentation commits (branch `arena/m3-a-audit`):** `0735d3d` (doc set), `abcf426` (manifest SHA), `0e3f86a` (manifest SHA amendment), `7a506f3` (test-run consistency), plus the correction commit(s) — see PR #2 (draft) for the exact head SHA at review time. The final commit contains this report, so an in-document hash cannot be pre-baked honestly.
**Source SHA (baseline):** `a7393fbbf0e1d61daf8b308d69836b8fe2d71b92` (M2 evidence commit; identical to PR #1 head)
**Code SHA at baseline:** `51247481abc37719d0bb2b9b4f6c46141b2a4c39` (M2 final)
**Audit branch:** `arena/m3-a-audit` (docs/evidence only; no production code modified; verified below)
**Diff vs baseline:** ONLY `docs/M3/` files — `M3_A_COMPONENT_INVENTORY.md`, `M3_A_SIX_JOURNEY_MATRIX.md`, `M3_A_AI_AND_RULE_DEPENDENCIES.md`, `M3_A_EMBEDDED_CONTROL_ARCHITECTURE.md`, `M3_A_DATA_AND_STATE_CONTINUITY.md`, `M3_A_EXECUTION_PLAN.md`, `M3_A_ACCEPTANCE_REPORT.md`, `m3_a_journey_capture_summary.json`. Production code / models / configs / tests / M1/M2 files: **zero modifications in this branch** (`git diff a7393fb..HEAD --name-only` = only docs/M3/ files). Future M3 feature branches may modify M2-inherited source files under the corrected standing rule (section 13) — see the preservation rule there and in M3_A_EXECUTION_PLAN.md.
**Tests run (see section 11 for run-by-run logs):**
- Run A (baseline, pre-install): `735 passed, 1 warning in 16.21s`
- Run B (post-install): `734 passed, 1 skipped, 1 warning in 13.02s`
- Run C (final at branch HEAD): `734 passed, 1 skipped, 1 warning in 18.01s`
- Six-journey capture: `6/6 journeys HTTP 200`
**AI model verification:**
- Tomato climate CatBoost: loaded (120 features)
- Cucumber climate ensemble: loaded, predicting (122 features)
- Tomato disease: loaded, predicting
- Cucumber disease: loaded, predicting (post-install, caveat documented)
**Journey capture summary:** `docs/M3/m3_a_journey_capture_summary.json` (sha256 `10a6a0b9c6d2d1e2a36c5ae28841d5729a13b6968ac93d5a1ca13718c2cf63bd`)
**Verification environment:** Python 3.11.2; fastapi 0.165.0; torch 2.15.0+cu132; lightgbm 4.7.0; xgboost 3.2.0; catboost 1.2.10; numpy 2.4.6; pandas 3.1.1; ultralytics 8.4.192; opencv-python-headless 5.1.0.95
**Note:** the journey capture was executed locally on `2026-11-22T01:39:28.857826+00:00`; the capture summary references the same UTC time. The M2 verification artifacts (`M2_verification/`) are unchanged on this branch.
