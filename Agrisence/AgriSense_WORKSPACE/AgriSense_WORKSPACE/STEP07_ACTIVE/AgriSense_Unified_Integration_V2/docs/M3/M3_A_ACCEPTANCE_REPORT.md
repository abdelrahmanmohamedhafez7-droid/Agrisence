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
| HEAD (audit branch) | `a7393fbbf0e1d61daf8b308d69836b8fe2d71b92` (M2 evidence commit) |
| Code SHA at this baseline | `51247481abc37719d0bb2b9b4f6c46141b2a4c39` |
| PR #1 | **OPEN unmerged** (head `a7393fb`, base `d80f903`) |
| Byte-identity vs accepted M2 evidence | **1042 files, 0 mismatches, 0 extras, 0 missing** |
| Test run A (baseline `a7393fb`, pre-install) | `735 passed, 1 warning in 16.21s` — 735 collected |
| Test run B (after installing ultralytics 8.4.192 + opencv-python-headless 5.1.0.95) | `734 passed, 1 skipped, 1 warning in 13.02s` — one test now skips deliberately because ultralytics IS installed |
| Test run C (final, at branch HEAD) | `734 passed, 1 skipped, 1 warning in 18.01s` (logged to `/tmp/m3_final_test_run.log`) |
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

---

## 8. Continuous embedded comms requirements (M3-F, NOT YET IMPLEMENTED)

**Required for M3-F:**
- MQTT/protocol (mTLS, device identity per farm/plot scope)
- Device identity / auth
- Cadence / timestamps (existing schema, extended)
- Desired-vs-reported state machine (rule output vs device report)
- Command IDs / sequence / idempotency
- Ack / retry / timeout
- Duplicate / late event handling
- Stale-state rejection (>600s)
- Reconnect with explicit safe-state
- Watchdog + safe-state on heartbeat loss
- Pump-on limits (duration, frequency)
- Vent limits (duration, frequency)
- Manual override precedence
- Durable history (event log)
- Simulation adapter for commissioning

---

## 9. NPK / soil-type requirements (owner-approved optional)

**A. Optional NPK participation (M3-C):**
- NPK must remain informational-only; bounded defensible influence only; no invented thresholds; EC-derived placeholder must NEVER score.
- Tests: NPK independent-vs-EC-derived-placeholder distinction; informational-only contract.

**B. Optional soil type (M3-C):**
- Soil type recorded as context; NOT compared against a fabricated criterion.
- Texture-specific narrative (not a score); texture ≠ growing_medium; no arbitrary penalties.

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

### 11.3 Run C — final, at branch HEAD (identical docs-only content; verifying the committed doc set)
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

**Dependency summary:** M3-B → (C, D, E) → F → G. No milestone merges PR #1 or changes M1/M2 files.

---

## 14. Unresolved decisions / owner follow-ups

1. **Tomato climate CatBoost temperature forecast:** `persistence_fallback` retained. Owner should confirm whether to retain as diagnostics-only or commission retraining.
2. **Cucumber disease release status:** external validation pending. Owner must decide whether to keep `development_only_external_validation_pending` or commission external validation.
3. **Tomato disease release status:** validation blocked. Owner must decide whether to unblock scientific validation.
4. **NPK independent-measurement policy:** owner must decide whether the optional M3-C NPK path should remain informational-only or escalate to bounded recommendation.
5. **Soil-type:** owner must decide whether texture-specific criteria should be included (advisory) or kept as context only.
6. **Open-field irrigation:** owner must confirm wiring open-field Rule 4 into the flow (or keep advisory-only).
7. **Vent priorities:** owner must decide whether hysteresis/anti-chatter/expiration/ack/failsafe/manual-override precedence are M3-E must-haves.
8. **Continuous embedded comms:** owner must decide on protocol (MQTT vs Modbus vs vendor-specific), auth (mTLS vs API token), cadence/timestamps, and durable-history retention.
9. **Confirmation of "M3-B→G" gate:** M3-A is audit/docs only; M3-B only after final owner review of this report.

---

## 15. Evidence manifest

**Documentation commits (branch `arena/m3-a-audit`):** `0735d3d` (doc set), `abcf426`, `0e3f86a` (manifest SHA amendments). See PR #2 (draft) for the exact head SHA at review time — the final commit contains this report, so an in-document hash cannot be pre-baked honestly.
**Source SHA (baseline):** `a7393fbbf0e1d61daf8b308d69836b8fe2d71b92` (M2 evidence commit; identical to PR #1 head)
**Code SHA at baseline:** `51247481abc37719d0bb2b9b4f6c46141b2a4c39` (M2 final)
**Audit branch:** `arena/m3-a-audit` (docs/evidence only; no production code modified; verified below)
**Diff vs baseline:** ONLY `docs/M3/` files — `M3_A_COMPONENT_INVENTORY.md`, `M3_A_SIX_JOURNEY_MATRIX.md`, `M3_A_AI_AND_RULE_DEPENDENCIES.md`, `M3_A_EMBEDDED_CONTROL_ARCHITECTURE.md`, `M3_A_DATA_AND_STATE_CONTINUITY.md`, `M3_A_EXECUTION_PLAN.md`, `M3_A_ACCEPTANCE_REPORT.md`, `m3_a_journey_capture_summary.json`. Production code / models / configs / tests / M1/M2 files: **zero modifications** (`git diff a7393fb..HEAD --name-only` = only docs/M3/ files).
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
