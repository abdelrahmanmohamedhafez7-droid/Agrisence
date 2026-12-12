# Navigation Tree & Six-Journey User Flows (CP02A)

**Checkpoint:** `P2_CP02A_FLUTTER_ARCHITECTURE_AND_DESIGN`  
**Machine-Readable Map:** `design/journey-screen-map.json`  
**Pinned Workflow Source:** `api/unified_workflow.py` (`WorkflowRequest`), `config/workflow_graph.json`

---

## 1. Verified Backend Journey Identifiers

The pinned backend defines journeys via the pair `(environment, scenario)` on `POST /api/v1/workflow/evaluate` (`ep_v1_workflow_evaluate_post`):

| Journey | Backend `environment` | Backend `scenario` | `crop` field | Planned Graph (`config/workflow_graph.json`) |
|---|---|---|---|---|
| **J1** | `open_field` | `plant_selected_crop` | Required (`crop != null`) | `rule1 -> weather_context -> rule2` |
| **J2** | `open_field` | `recommend_crop` | Must be `null` | `rule1 -> weather_context -> rule2` |
| **J3** | `open_field` | `monitor_existing_crop` | Required | `rule1 -> weather_context -> rule4 -> disease_model -> rule5` |
| **J4** | `greenhouse` | `plant_selected_crop` | Required (`crop != null`) | `rule1 -> greenhouse_observations -> rule2` |
| **J5** | `greenhouse` | `recommend_crop` | Must be `null` | `rule1 -> greenhouse_observations -> rule2` |
| **J6** | `greenhouse` | `monitor_existing_crop` | Required | `rule1 -> climate_model -> rule3 -> rule4 -> disease_model -> rule5` |

---

## 2. Declarative Navigation Tree & Route Guards

```text
/bootstrap
  ├── /splash              (SCR-A01: health + integration status check)
  ├── /preferences         (SCR-A02: first-run language EN/AR & theme Light/Dark)
  └── /onboarding          (SCR-A03: product scope, safety & non-actuation disclosure)
/auth  [G01 Proposed Gate]
  ├── /session             (SCR-A04: login / logout / session expiry)
  └── /membership          (SCR-A05: farm membership & role selection)
/context
  ├── /farms               (SCR-B01: farm scope selection)
  ├── /units               (SCR-B02: plot [open_field] vs greenhouse [greenhouse])
  ├── /devices             (SCR-B03: device & sensor commissioning status)
  ├── /crop-sessions       (SCR-B04: active/past crop session selection)
  ├── /crops               (SCR-B05: crop catalog vs trained-model distinction)
  └── /site-inputs         (SCR-B06: soil, growing medium, weather/observation inputs)
/shell (Authenticated / Dev-Candidate Context Shell)
  ├── /pre-planting        [Guard: pre-planting mode; NEVER exposes pump/vent controls]
  │    ├── /selected       (SCR-C01: J1 / J4)
  │    ├── /ranked         (SCR-C02: J2 / J5)
  │    └── /details        (SCR-C03: suitability reasons & scientific limitations)
  ├── /monitoring          [Guard: existing cultivation J3 or J6]
  │    ├── /open-field     (SCR-D01: J3 dashboard; hides ventilation)
  │    ├── /greenhouse     (SCR-D02: J6 dashboard; independent R3/R4/R5 cards)
  │    ├── /sensors/:id    (SCR-D03: sensor detail, provenance, quality, calibration)
  │    ├── /history        (SCR-D04: time-series + accessible table)
  │    └── /climate-branches (SCR-D05: 6-sample/5-min climate forecast & R3/R4/R5 split)
  ├── /irrigation          [Guard: J3 (explicit opt-in) or J6; blocked on J1/J2/J4/J5]
  │    ├── /overview       (SCR-E01: water availability & Rule 4 advice)
  │    ├── /pump-lifecycle (SCR-E02: operation timeline; simulation/blocked disclosed)
  │    ├── /water-accounting (SCR-E03: reserved / delivered / uncertain water)
  │    └── /schedule-control (SCR-E04: manual/scheduled intent, stop, reconciliation)
  ├── /ventilation         [Guard: ONLY J6 greenhouse; HARD BLOCKED on open_field J1-J3 & J4/J5]
  │    ├── /overview       (SCR-F01: Rule 3 summary & weather/dwell constraints)
  │    ├── /window-a       (SCR-F02: Window A independent card & history)
  │    ├── /window-b       (SCR-F03: Window B independent card & history)
  │    └── /interlocks     (SCR-F04: interlocks, refusals, requested vs confirmed/unknown)
  ├── /disease             [Guard: J3 or J6; image capture != R5 diagnosis]
  │    ├── /capture        (SCR-G01: capture request + pending/failed)
  │    ├── /upload-receipt (SCR-G02: upload & server receipt ONLY)
  │    ├── /inference      (SCR-G03: Rule 5 / model lifecycle, abstained/unsupported)
  │    └── /history        (SCR-G04: access-controlled image & result history)
  ├── /automation          (SCR-H01: monitoring, scheduler & safe pause/stop)
  ├── /alerts
  │    ├── /incidents      (SCR-H02: alerts, severity, ack & resolution)
  │    └── /preferences    (SCR-H03: notification channels & delivery failures)
  ├── /reports             (SCR-I01: scoped histories & reports)
  └── /settings
       ├── /overview       (SCR-I02: account & app settings)
       ├── /appearance     (SCR-I03: independent EN/AR & Light/Dark)
       ├── /network-cache  (SCR-I04: network, help, privacy & cache clear)
       ├── /diagnostics    (SCR-I05: authorized redacted diagnostics)
       └── /components     (SCR-I06: proposed G05 component-version management)
```

---

## 3. Detailed Six-Journey Specifications

### J1 — Open field, pre-planting, selected crop (`open_field` / `plant_selected_crop`)
- **Entry Requirements:** Bootstrap ok; farm + `open_field` plot selected; user picks a specific crop from catalog (`SCR-B05`).
- **User Intent:** Check whether a chosen crop is suitable for an open-field plot before planting.
- **Required Form Inputs & Units:** `crop` (untranslated ID), soil pH (`0–14`), N/P/K (`mg/kg`), soil moisture (`%`), optional `soil_type`, optional `weather` or `(weather_latitude, weather_longitude)` + `weather_source`, optional `planting_date` (`YYYY-MM-DD`) & `planting_intent`.
- **Flow:** `SCR-A01 -> SCR-B01 -> SCR-B02 -> SCR-B05 -> SCR-B06 -> SCR-C01 -> SCR-C03`.
- **Endpoints:** `ep_v1_profiles_crops_get`, `ep_v1_profiles_crops_by_id_get`, `ep_v1_providers_get`, `ep_v1_workflow_plan_get`, `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post`; proposed `G01-FARMS-LIST-V1`, `G01-UNITS-LIST-V1`, `G06-PREPLANT-PERSIST-V1`.
- **Backend-Owned Decisions & Output:** Rule 1 + weather context + Rule 2 suitability classification, limiting soil/climate factors, seasonal warnings.
- **States & Unavailable Operations:** Loading skeleton during POST; `422` field highlights; disabled/archived crops (`wheat`, `maize`) rejected with explicit unsupported banner; **no actuation, no ventilation, no disease inference**.
- **Acceptance Scenarios:** (1) Valid tomato open-field request displays backend verdict without actuation buttons; (2) Archived crop `wheat` cannot be submitted as active recommendation and shows disabled badge; (3) Navigation to `/ventilation/*` is guard-blocked.

### J2 — Open field, pre-planting, ranked alternatives (`open_field` / `recommend_crop`)
- **Entry Requirements:** Open-field plot selected; `crop` explicitly cleared (`null`).
- **User Intent:** Obtain backend-ranked candidate crops for open-field soil & season conditions.
- **Flow:** `SCR-A01 -> SCR-B01 -> SCR-B02 -> SCR-B06 -> SCR-C02 -> SCR-C03`.
- **Endpoints:** `ep_v1_profiles_crops_get`, `ep_v1_providers_get`, `ep_v1_workflow_plan_get`, `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post`.
- **Backend-Owned Decisions & Output:** Ordered crop ranking list (`SCR-C02`) with per-crop suitability score/reasons (`SCR-C03`) plus catalog-vs-model distinction note (enabled catalog crop != active climate/disease pipeline).
- **Unavailable Operations:** Client-side re-ranking, actuation, greenhouse ventilation.
- **Acceptance Scenarios:** (1) `crop` is omitted/`null` in payload; (2) Empty ranking list renders `Empty` state rather than local fallback; (3) Tapping a ranked crop opens `SCR-C03` without starting irrigation or actuation.

### J3 — Open field, existing cultivation (`open_field` / `monitor_existing_crop`)
- **Entry Requirements:** Open-field plot + active crop session (`SCR-B04`) with planted `crop`.
- **User Intent:** Monitor existing open-field crop, review optional Rule 4 irrigation advisory (explicit simulation opt-in where supported), and optionally upload a leaf photo for bounded Rule 5 disease advisory.
- **Flow:** `SCR-B04 -> SCR-D01 -> (SCR-D03/D04 | SCR-E01..E03 | SCR-G01..G03 | SCR-H02)`.
- **Endpoints:** `ep_v1_profiles_crops_get`, `ep_v1_providers_get`, `ep_v1_guidance_coverage_get`, `ep_v1_image_guidance_by_crop_get`, `ep_v1_irrigation_state_get`, `ep_v1_models_get`, `ep_v1_workflow_plan_get`, `ep_v1_workflow_evaluate_post`, `ep_v1_workflow_monitor_post`, `ep_v1_disease_predict_post`, `ep_v1_rules_5_evaluate_post`.
- **Unavailable Operations:** **Greenhouse ventilation (`Rule 3`, Window A/B) is completely hidden and route-blocked**; greenhouse climate prediction is unavailable; live physical actuation is blocked until hardware commissioning.
- **Acceptance Scenarios:** (1) Ventilation tab/cards never render in J3; (2) Uploading a leaf photo shows `Image Received — Not Yet Diagnosed` until separate inference completes; (3) Missing weather shows degraded/unavailable weather banner without synthetic values.

### J4 — Greenhouse, pre-planting, selected crop (`greenhouse` / `plant_selected_crop`)
- **Entry Requirements:** Greenhouse unit selected (`SCR-B02`), user selects a crop (`SCR-B05`).
- **User Intent:** Evaluate selected crop suitability inside a greenhouse prior to planting, optionally including structural capability (`greenhouse_capability`) and baseline indoor observations.
- **Flow:** `SCR-B02 -> SCR-B05 -> SCR-B06 -> SCR-C01 -> SCR-C03`.
- **Endpoints:** `ep_v1_profiles_crops_get`, `ep_v1_profiles_crops_by_id_get`, `ep_v1_workflow_plan_get`, `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post`.
- **Scientific Limitations & Unavailable Operations:** Catalog `greenhouse_compatible=true` (9 crops) does **not** imply climate/disease model support (only `tomato` and `cucumber` pipelines exist). **Pre-planting never exposes pump or Window A/B actuation.**
- **Acceptance Scenarios:** (1) Evaluating `pepper` (if catalog-enabled) succeeds via Rule 1/2 if supported by backend while warning that automated climate/disease pipelines remain unavailable; (2) Pump/vent controls are hidden and guard-blocked.

### J5 — Greenhouse, pre-planting, ranked alternatives (`greenhouse` / `recommend_crop`)
- **Entry Requirements:** Greenhouse unit selected; `crop=null`.
- **User Intent:** Discover backend-ranked greenhouse crop options for current substrate/soil and structural context.
- **Flow:** `SCR-B02 -> SCR-B06 -> SCR-C02 -> SCR-C03`.
- **Endpoints:** `ep_v1_profiles_crops_get`, `ep_v1_workflow_plan_get`, `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post`.
- **Acceptance Scenarios:** Ranked output separates catalog suitability from trained-model pipeline readiness (`tomato`, `cucumber`), and prevents actuation.

### J6 — Greenhouse, existing cultivation (`greenhouse` / `monitor_existing_crop`)
- **Entry Requirements:** Greenhouse unit + active crop session (`SCR-B04`), optionally cadenced 5-min readings (`6` samples, `10` climate features) and device status.
- **User Intent:** Monitor indoor climate & soil sensors, inspect 10-min climate forecast (when `tomato`/`cucumber` pipeline ready), review independent **Rule 3 (ventilation)**, **Rule 4 (irrigation)**, and optional **Rule 5 (disease)** branches, and inspect Window A / Window B / Pump states safely.
- **Flow:** `SCR-B04 -> SCR-D02 -> (SCR-D03..D05 | SCR-E01..E04 | SCR-F01..F04 | SCR-G01..G04 | SCR-H01..H03 | SCR-I01)`.
- **Independent Branch Rule:** Failure, missing data, or abstention in Rule 3, Rule 4, or Rule 5 **never** gates or masks the other two branches, and never collapses into one combined status badge.
- **Independent Window Rule:** Window A (`SCR-F02`) and Window B (`SCR-F03`) keep independent targets, confirmed-vs-unknown positions, dwell timers, and histories.
- **Scientific Limitations:** `BH1750` lux != `Iglob`/PPFD; single indoor `BME280` does not measure outdoor weather; `YF-S401` uncalibrated pulses != litres; float switches != tank percentage; `MQ135` != true CO₂ ppm; hardware `mode="disabled"` (`BLOCKED`).
- **Acceptance Scenarios:** (1) Climate forecast for `strawberry` fails closed / marks unsupported rather than falling back to `tomato`; (2) Dispatched Window A command displays `Dispatched — Physical Position Unknown`, leaving Window B unchanged; (3) Uncalibrated flow pulses never display litre totals.
