# Screen Flow, Safety Presentation & Contract Conformance Matrix (CP02A)

**Checkpoint:** `P2_CP02A_FLUTTER_ARCHITECTURE_AND_DESIGN`  
**Machine-Readable Screen Contracts:** `design/screen-contracts.json` (`40` screens across Families A–I)  
**Journey Map:** `design/journey-screen-map.json` (`J1`–`J6`)  
**Corrected Endpoint Inventory:** `contracts/endpoint-inventory.json` (`57` routes, `0` production-eligible)

---

## 1. Screen Inventory & Contract Availability Matrix

| Screen ID | Family | Name (EN) | Journeys | Availability State | Current Endpoints | Proposed Contracts | Prod Approved |
|---|---|---|---|---|---|---|---|
| `SCR-A01` | A | Splash & Service Availability | `J1–J6` | `CURRENT_OBSERVED_BOUNDED_RESPONSE` | `ep_v1_health_get`, `ep_v1_integration_status_get` | — | `false` |
| `SCR-A02` | A | First-Run Language & Theme Setup | `J1–J6` | `CURRENT_SOURCE_BACKED_CANDIDATE` | — | — | `false` |
| `SCR-A03` | A | Product & Safety Onboarding | `J1–J6` | `CURRENT_SOURCE_BACKED_CANDIDATE` | — | — | `false` |
| `SCR-A04` | A | Sign-In, Logout & Session Expiry | `J1–J6` | `PROPOSED_MOCK_ONLY` | — | `G01-AUTH-LOGIN-V1`, `G01-AUTH-LOGOUT-V1`, `G01-AUTH-REFRESH-V1` | `false` |
| `SCR-A05` | A | Proposed Membership & Role Selection | `J1–J6` | `PROPOSED_MOCK_ONLY` | — | `G01-MEMBERSHIPS-V1` | `false` |
| `SCR-B01` | B | Farm Selection | `J1–J6` | `PROPOSED_MOCK_ONLY` | `ep_v1_integration_status_get` | `G01-FARMS-LIST-V1` | `false` |
| `SCR-B02` | B | Plot or Greenhouse Selection | `J1–J6` | `PROPOSED_MOCK_ONLY` | `ep_v1_workflow_plan_get` | `G01-UNITS-LIST-V1` | `false` |
| `SCR-B03` | B | Device & Sensor Presentation | `J3, J6` | `CURRENT_OBSERVED_BOUNDED_RESPONSE` | `ep_v1_iot_status_get`, `ep_v1_sensors_registry_get`, `ep_v1_sensors_mapping_get` | `G01-DEVICES-LIST-V1` | `false` |
| `SCR-B04` | B | Crop-Session Selection | `J1–J6` | `PROPOSED_MOCK_ONLY` | `ep_v1_profiles_crops_get`, `ep_v1_workflow_plan_get` | `G01-SESSIONS-LIST-V1` | `false` |
| `SCR-B05` | B | Crop Catalog & Eligibility Browser | `J1, J2, J4, J5` | `CURRENT_OBSERVED_BOUNDED_RESPONSE` | `ep_v1_profiles_crops_get`, `ep_v1_profiles_crops_by_id_get`, `ep_v1_models_registry_get`, `ep_v1_models_crops_get` | — | `false` |
| `SCR-B06` | B | Soil, Site & Supported Weather Form | `J1, J2, J4, J5` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_providers_get`, `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post` | — | `false` |
| `SCR-C01` | C | Selected-Crop Suitability (J1 & J4) | `J1, J4` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post` | `G06-PREPLANT-PERSIST-V1` | `false` |
| `SCR-C02` | C | Ranked Crop Alternatives (J2 & J5) | `J2, J5` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post` | `G06-PREPLANT-PERSIST-V1` | `false` |
| `SCR-C03` | C | Suitability Details & Limitations | `J1, J2, J4, J5` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_profiles_crops_by_id_get`, `ep_v1_pre_planting_evaluate_post` | — | `false` |
| `SCR-D01` | D | Open-Field Monitoring Dashboard (J3) | `J3` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_workflow_monitor_post`, `ep_v1_workflow_evaluate_post`, `ep_v1_irrigation_state_get`, `ep_v1_providers_get` | `G01-SESSIONS-LIST-V1`, `G04-ALERTS-LIST-V1` | `false` |
| `SCR-D02` | D | Greenhouse Monitoring Dashboard (J6) | `J6` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_workflow_monitor_post`, `ep_v1_workflow_evaluate_post`, `ep_v1_iot_status_get`, `ep_v1_irrigation_state_get`, `ep_v1_models_registry_get` | `G01-SESSIONS-LIST-V1`, `G04-ALERTS-LIST-V1` | `false` |
| `SCR-D03` | D | Sensor Detail, Provenance & Freshness | `J3, J6` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_sensors_registry_get`, `ep_v1_sensors_mapping_get`, `ep_v1_iot_status_get` | — | `false` |
| `SCR-D04` | D | Current & Historical Observations | `J3, J6` | `PROPOSED_MOCK_ONLY` | `ep_v1_sensors_mapping_get` | `G02-TELEMETRY-HISTORY-V1` | `false` |
| `SCR-D05` | D | Climate Prediction & R3/R4/R5 Split | `J6` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_cycle_post`, `ep_v1_workflow_evaluate_post`, `ep_v1_models_registry_get`, `ep_v1_models_get` | — | `false` |
| `SCR-E01` | E | Water Availability & Rule 4 Advice | `J3, J6` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_irrigation_state_get`, `ep_v1_workflow_evaluate_post` | — | `false` |
| `SCR-E02` | E | Pump Operation Lifecycle | `J3, J6` | `SIMULATION_ONLY` | `ep_v1_pump_sim_operations_get`, `ep_v1_pump_sim_operation_by_id_get`, `ep_v1_iot_status_get` | — | `false` |
| `SCR-E03` | E | Reserved, Delivered & Uncertain Water | `J3, J6` | `SIMULATION_ONLY` | `ep_v1_pump_sim_accounting_get`, `ep_v1_irrigation_state_get` | — | `false` |
| `SCR-E04` | E | Manual/Scheduled Intent & Stop | `J6` | `BLOCKED` | `ep_v1_iot_status_get` | `G02-PUMP-INTENT-V1`, `G02-PUMP-STOP-V1` | `false` |
| `SCR-F01` | F | Ventilation Overview & Interlocks | `J6` | `SIMULATION_ONLY` | `ep_v1_vent_sim_state_get`, `ep_v1_iot_status_get`, `ep_v1_workflow_evaluate_post` | — | `false` |
| `SCR-F02` | F | Window A Independent Lifecycle | `J6` | `BLOCKED` | `ep_v1_vent_sim_state_get`, `ep_v1_vent_sim_operation_by_id_get`, `ep_v1_iot_status_get` | `G02-VENT-INTENT-V1` | `false` |
| `SCR-F03` | F | Window B Independent Lifecycle | `J6` | `BLOCKED` | `ep_v1_vent_sim_state_get`, `ep_v1_vent_sim_operation_by_id_get`, `ep_v1_iot_status_get` | `G02-VENT-INTENT-V1` | `false` |
| `SCR-F04` | F | Interlocks & Requested-vs-Confirmed | `J6` | `SIMULATION_ONLY` | `ep_v1_vent_sim_overrides_get`, `ep_v1_vent_sim_override_by_id_get`, `ep_v1_vent_sim_state_get` | — | `false` |
| `SCR-G01` | G | Camera Capture Request | `J3, J6` | `PROPOSED_MOCK_ONLY` | `ep_v1_image_guidance_by_crop_get`, `ep_v1_iot_status_get` | `G03-CAMERA-CAPTURE-V1`, `G03-CAMERA-CAPTURE-STATUS-V1` | `false` |
| `SCR-G02` | G | Image Upload & Server Receipt Only | `J3, J6` | `PROPOSED_MOCK_ONLY` | `ep_v1_image_guidance_by_crop_get` | `G03-IMAGE-UPLOAD-V1` | `false` |
| `SCR-G03` | G | Rule 5 Inference & Limitations | `J3, J6` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_disease_predict_post`, `ep_v1_rules_5_evaluate_post`, `ep_v1_models_registry_get`, `ep_v1_guidance_coverage_get` | `G03-DISEASE-JOB-V1` | `false` |
| `SCR-G04` | G | Access-Controlled Image History | `J3, J6` | `PROPOSED_MOCK_ONLY` | — | `G01-IMAGE-HISTORY-V1` | `false` |
| `SCR-H01` | H | Automation & Scheduler Status | `J3, J6` | `PROPOSED_MOCK_ONLY` | `ep_v1_integration_status_get`, `ep_v1_iot_status_get` | `G02-AUTOMATION-STATUS-V1`, `G02-SCHEDULER-JOBS-V1`, `G02-AUTOMATION-PAUSE-V1` | `false` |
| `SCR-H02` | H | Alerts, Incidents & Resolution | `J3, J6` | `PROPOSED_MOCK_ONLY` | — | `G04-ALERTS-LIST-V1`, `G04-ALERTS-ACK-V1`, `G04-ALERTS-RESOLVE-V1` | `false` |
| `SCR-H03` | H | Notification Prefs & Provider Status | `J3, J6` | `PROPOSED_MOCK_ONLY` | — | `G04-NOTIF-PREFS-V1` | `false` |
| `SCR-I01` | I | Scoped Histories & Reports | `J1–J6` | `PROPOSED_MOCK_ONLY` | `ep_v1_profiles_crops_get` | `G01-REPORTS-EXPORT-V1` | `false` |
| `SCR-I02` | I | Account & Application Settings | `J1–J6` | `CURRENT_OBSERVED_BOUNDED_RESPONSE` | `ep_v1_health_get` | — | `false` |
| `SCR-I03` | I | Language (EN/AR) & Theme Settings | `J1–J6` | `CURRENT_SOURCE_BACKED_CANDIDATE` | — | — | `false` |
| `SCR-I04` | I | Network, Help, Privacy & Cache | `J1–J6` | `CURRENT_OBSERVED_BOUNDED_RESPONSE` | `ep_v1_health_get`, `ep_v1_integration_status_get` | — | `false` |
| `SCR-I05` | I | Authorized Diagnostics | `J3, J6` | `CURRENT_SOURCE_BACKED_CANDIDATE` | `ep_v1_integration_status_get`, `ep_v1_components_get`, `ep_v1_iot_contracts_get`, `ep_v1_workflow_dependencies_get` | — | `false` |
| `SCR-I06` | I | Proposed Component Management | `J6` | `PROPOSED_MOCK_ONLY` | `ep_v1_components_get`, `ep_v1_models_registry_get` | `G05-COMPONENTS-ROLLOUT-V1` | `false` |

Detailed per-screen specifications live in `screens/family-a-bootstrap-onboarding.md` through `screens/family-i-reports-settings.md`.

---

## 2. Mandatory Data & Safety Presentation Invariants

| Requirement | Mandatory Flutter Presentation Rule |
|---|---|
| **IDs & Scope** | Display `farm_id` / `plot_id` / `unit_id` explicitly in header breadcrumbs; switching scope invalidates cached views. `farm`/`plot` are scope partitions, never tenant authorization. |
| **UTC Wire & Farm TZ** | All HTTP timestamps are UTC ISO-8601; parse as UTC and render in the farm's configured timezone (`tzName`), or explicitly label `UTC` if unknown. |
| **Units & Missing Values** | Every metric shows explicit localized units (`°C`/`°م`, `%`, `L`/`لتر`, `lx`/`لوكس`, `s`/`ث`, `min`/`دقيقة`). Missing (`null`) values render as `-- (unavailable)`, **never `0`**. |
| **Sensor Provenance & Freshness** | Attach sensor origin (`indoor_bme280`, `bh1750_lux`, `mq135_gas_index`, `yf_s401`, `float_switch`) and freshness age; readings past cadence show `Stale` badge and disable fresh-only inference. |
| **Unknown Enums & Unsupported Crops** | Unrecognized backend enums render safely with raw token + warning badge. Archived/unsupported crops fail closed; never fall back to `tomato` or `cucumber`. |
| **Model Availability & Versions** | Show exact model version (`cucumber v1`, `tomato v1`) and validation status (`external_validation_pending`, `validation_blocked_development_only`); catalog eligibility != trained model readiness. |
| **Partial Branch Outcomes** | Rule 3 (ventilation), Rule 4 (irrigation), and optional Rule 5 (disease) render as independent cards; failure/abstention in one never blocks or hides the others. |
| **Physical vs Requested State** | `requested`, `authorized`, `dispatched`, `acknowledged` never render as `confirmed`. PWM duty never displays as physical window angle. Window A and Window B stay completely independent. |
| **Camera vs Diagnosis** | Upload receipt (`SCR-G02`) explicitly states **Receipt Only — Not Diagnosed**. Rule 5 (`SCR-G03`) is a separate lifecycle step and never runs on missing/corrupt images. |
| **Hardware & Sensor Prohibitions** | Uncalibrated `YF-S401` pulses never become litres; two float switches never become tank %; `BH1750` lux never becomes PPFD/`Iglob` without an approved contract; `MQ135` never becomes genuine CO₂ ppm. |
| **Security & Offline Rules** | Zero client-side R1–R5/dose/ranking logic, zero direct MQTT, zero hardcoded admin/adapter tokens, zero global TLS bypass (`badCertificateCallback`), and zero offline actuation queues. |

---

## 3. Current vs Future (`G01`–`G06`) Contract Separation

All `40` screens classify capabilities strictly using the six allowed availability states (`CURRENT_OBSERVED_BOUNDED_RESPONSE`, `CURRENT_SOURCE_BACKED_CANDIDATE`, `SIMULATION_ONLY`, `PROPOSED_MOCK_ONLY`, `BLOCKED`, `NOT_APPLICABLE`), with `0` routes approved for production exposure (`ui_exposure_eligible_for_production=false` across all `57` routes in `contracts/endpoint-inventory.json`):

- **`G01` Users, Roles & Tenant Scope:** `G01-AUTH-LOGIN-V1`, `G01-AUTH-LOGOUT-V1`, `G01-AUTH-REFRESH-V1`, `G01-MEMBERSHIPS-V1`, `G01-FARMS-LIST-V1`, `G01-UNITS-LIST-V1`, `G01-DEVICES-LIST-V1`, `G01-SESSIONS-LIST-V1`, `G01-IMAGE-HISTORY-V1`, `G01-REPORTS-EXPORT-V1` (`PROPOSED_MOCK_ONLY`).
- **`G02` Durable Scheduling & Intent/History:** `G02-AUTOMATION-STATUS-V1`, `G02-SCHEDULER-JOBS-V1`, `G02-AUTOMATION-PAUSE-V1`, `G02-PUMP-INTENT-V1`, `G02-PUMP-STOP-V1`, `G02-VENT-INTENT-V1`, `G02-TELEMETRY-HISTORY-V1` (`PROPOSED_MOCK_ONLY`).
- **`G03` Camera & Disease Lifecycle:** `G03-CAMERA-CAPTURE-V1`, `G03-CAMERA-CAPTURE-STATUS-V1`, `G03-IMAGE-UPLOAD-V1`, `G03-DISEASE-JOB-V1` (`PROPOSED_MOCK_ONLY`).
- **`G04` Alerts & Notifications:** `G04-ALERTS-LIST-V1`, `G04-ALERTS-ACK-V1`, `G04-ALERTS-RESOLVE-V1`, `G04-NOTIF-PREFS-V1` (`PROPOSED_MOCK_ONLY`).
- **`G05` Component Management:** `G05-COMPONENTS-ROLLOUT-V1` (`PROPOSED_MOCK_ONLY`).
- **`G06` Integrated Workflow Acceptance:** `G06-PREPLANT-PERSIST-V1` (`PROPOSED_MOCK_ONLY`).

## R1A field qualification overlay
The 112 screen mappings are qualified in `contracts/SCREEN_FIELD_BINDING_MATRIX.json`: nine observed in isolated fixtures, one explicit crop-id presentation alias, five proposed local states, 61 future mock-only requirements and 36 unresolved fail-closed fields. A mapping on this screen matrix is not evidence of an available backend field. For every unresolved or proposed value render unavailable pending approval; do not use it to enable a control. Component registry is diagnostic, not an authorization gate.
