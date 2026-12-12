# Journey, Rule, Model, and Sensor Applicability (CP01)

**Source cut:** pinned backend `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`; workflow graph `config/workflow_graph.json`, crop catalog `config/profiles_dynamic_draft.json`, climate config/registry, disease registry, feature mapping, and owner hardware inventory v2.  
**Evidence level:** source-contract inspection plus the safe GET/negative-validation probe described in `../evidence/CP01-runtime-verification.md`. Workflow, scientific and physical behavior is not accepted as runtime or field verified by CP01.

## Journey plan from the pinned workflow graph

Each plan is conditional and runs optional nodes only with required data. The plan is not permission to actuate.

| Environment / scenario | Planned sequence | Applicability and constraints | Classification |
|---|---|---|---|
| Open field / `recommend_crop` | `rule1 → weather_context → rule2` | Pre-planting crop/soil and weather assessment. No greenhouse ventilation; no actuation. | `IMPLEMENTED_NOT_VERIFIED` |
| Open field / `plant_selected_crop` | `rule1 → weather_context → rule2` | Pre-planting assessment for selected crop. Selection/ranking belongs to backend; no actuation. | `IMPLEMENTED_NOT_VERIFIED` |
| Open field / `monitor_existing_crop` | `rule1 → weather_context → rule4 → disease_model → rule5` | Rule 4 is an optional independent branch and only runs when its own irrigation inputs are supplied; explicit software-only simulation opt-in applies to open-field irrigation evaluation. Disease path requires a real image. Rule 5 is bounded/optional. Rule 3 greenhouse ventilation is not applicable. | `IMPLEMENTED_NOT_VERIFIED` (simulation branch `SIMULATION_ONLY`) |
| Greenhouse / `recommend_crop` | `rule1 → greenhouse_observations → rule2` | Greenhouse observations are optional and only consumed when supplied. No actuation; no model fallback implied by catalog. | `IMPLEMENTED_NOT_VERIFIED` |
| Greenhouse / `plant_selected_crop` | `rule1 → greenhouse_observations → rule2` | Same pre-planting boundary. Do not expose pump/vent actions. | `IMPLEMENTED_NOT_VERIFIED` |
| Greenhouse / `monitor_existing_crop` | `rule1 → climate_model → rule3 → rule4 → disease_model → rule5` | Optional nodes run only with their own inputs. Climate model requires six cadenced readings and an enabled crop pipeline. Rule 3 safety and Rule 4 irrigation are independent; failure or absence in one must not gate or fabricate the other. Disease requires a real image. Rule 5 is optional/bounded. Vent lifecycle remains simulation only. | `IMPLEMENTED_NOT_VERIFIED` (vent and pump lifecycle `SIMULATION_ONLY`) |

The workflow `GET /api/v1/workflow/plan` returned HTTP 200 in the temporary isolated ASGI probe; this verifies that read-only response only, not journey execution. No positive `POST` workflow was attempted.

## Rule boundaries

| Rule / capability | Current applicability | Client handling / guardrail | CP01 classification |
|---|---|---|---|
| Rule 1 (pre-planting baseline/assessment) | Pre-planting and workflow context; backend-owned | Present result and backend status. Do not recompute or rank crops locally. No actuation. | `IMPLEMENTED_NOT_VERIFIED` |
| Rule 2 (crop suitability/ranking) | Pre-planting; evaluated with Rule 1/context | Treat ranking/decision as server output. Catalog membership is not automatic eligibility or a guarantee of model support. No unsupported-crop fallback. | `IMPLEMENTED_NOT_VERIFIED` |
| Rule 3 (greenhouse ventilation advisory/safety) | Greenhouse monitoring only where requested and safety evidence is explicit; never open-field | Keep advisory/state distinct from movement. Do not translate a desired window position into confirmed position. Do not conflate Window A and Window B. | `SIMULATION_ONLY` for vent lifecycle endpoints; physical path `BLOCKED`; open-field `NOT_APPLICABLE` |
| Rule 4 (irrigation decision) | May run independently when its own inputs are present; in open-field evaluation explicit simulation opt-in is required | Decision/recommended dose is not water delivered. Measured confirmed delivery uses a trusted internal adapter endpoint, not a farmer-facing action. Do not expose simulator mutation. | `IMPLEMENTED_NOT_VERIFIED`; pump lifecycle `SIMULATION_ONLY` |
| Rule 5 (disease guidance) | Optional after/alongside disease path and only with valid supported result/context | Guidance is confidence-bounded and advisory. It is not certified diagnosis, treatment, pesticide prescription, or actuator command. Do not run it as a fallback for missing/corrupt image or unsupported crop. | `IMPLEMENTED_NOT_VERIFIED`; specialist approval `BLOCKED` |
| Climate prediction | Greenhouse crop monitoring when explicitly requested, history ready, crop pipeline enabled | Backend owns preprocessing, inference and deployment policy. Six samples, five-minute cadence, ten features, ten-minute horizon. Do not invent conversions or infer an unconfigured crop model. | `IMPLEMENTED_NOT_VERIFIED` |
| Disease image model | Tomato/cucumber only in current active registry, subject to image validation and model status | Upload is inference input, not diagnosis. No CP01 image inference run. Keep model version/confidence/status exact; Rule 5 is separate advisory. | `IMPLEMENTED_NOT_VERIFIED`; release acceptance `BLOCKED` |

## Crop and model applicability

### Profile catalog versus pipelines

- Dynamic profile draft has **20** crop records: **18 enabled**; **wheat** and **maize** are disabled/archived.
- **Nine** enabled profiles mark greenhouse support.
- Profile/catalog records are research-supported/unverified data. A profile being enabled or greenhouse-compatible is not evidence of a trained, installed, validated or currently loaded model.
- Separate climate pipeline config enables only **tomato** and **cucumber**. Unknown crop or missing enabled pipeline rejects; it must not fall back to another crop's model.
- The profile list and model registry are separate contracts; don't infer pipeline status from catalog count or vice versa.

### Climate model contracts

- Ordered model features: `Tair`, `Rhair`, `CO2air`, `VentLee`, `Ventwind`, `Tout`, `Rhout`, `Windsp`, `Rain`, `Iglob`.
- Six chronological readings at five-minute cadence; timezone-aware timestamps and finite/physical-value checks; forecast horizon 10 minutes.
- Tomato uses configured `PredictionPipeline` (CatBoost plus GRU family). Temperature deployment policy is `persistence_fallback` because chronological test did not beat persistence; CatBoost output remains diagnostic. Humidity uses GRU. Do not report a diagnostic CatBoost value as deployed temperature forecast.
- Cucumber uses `CucumberPredictionPipeline` (LightGBM, XGBoost and ExtraTrees family) with 122 engineered features; current prediction outputs are combined with current temperature/RH as configured by the backend.
- Feature mapping contains source unit/encoding documentation gaps. Never guess conversions, substitute lux for `Iglob`, or turn absent outdoor values into fabricated measurements.
- Safe CP01 health/registry GETs reported models not loaded in that temporary runtime; no climate inference was run.

### Disease model contracts

- Registry active entries: cucumber v1 and tomato v1.
- **Cucumber v1:** EfficientNet-B0 + YOLO11n selective ROI fusion; six declared classes; confidence unit `percent`; crop input is EXIF-transposed RGB, aspect-preserving fit/pad to 224×224 with gray `#808080`; detector image size 640. `development_only_external_validation_pending`. ROI confidence is not independently calibrated; “Not Supported” does not establish general unknown-disease detection.
- **Tomato v1:** EfficientNet-B0; ten declared classes; confidence unit `probability`; EXIF-transposed RGB and direct 224×224 resize. `validation_blocked_development_only`.
- Image input validator accepts JPEG/PNG, applies file/pixel/minimum-size limits, EXIF orientation, and RGB conversion. A camera upload alone is not model execution; malformed/unreadable/unsupported input must not be converted into a diagnosis.
- Rule 5 guidance status remains draft/research advisory and specialist review is pending. No treatment or disease certainty is established by this contract.

## Sensor and owner-hardware boundaries

Owner inventory v2 status is `RECORDED_NOT_COMMISSIONED` and is an intended BOM, not proof of purchase, installation, calibration, wiring, energization, or operation. Hardware actuation is disabled. Every physical capability remains `BLOCKED` pending separate commissioning.

| Candidate sensor/part | Current evidence / limitation | Client contract consequence |
|---|---|---|
| One BME280 | Intended indoor temperature/RH/pressure; one part cannot measure indoor and outdoor simultaneously; pressure is not a climate feature in this model contract; no calibration/range verification. | Missing outdoor readings remain unavailable; do not synthesize them. |
| BH1750 lux | Lux is not solar radiation `Iglob` or verified PPFD/DLI; no dedicated PPFD/PAR/radiation sensor is in the inventory; conversion estimate is uncalibrated. | Never map lux to `Iglob`/PPFD as if measured or validated. |
| YF-S401 flow sensor | Pulse-to-volume conversion and pump compatibility require calibration; no pulses-per-liter constant is established. | No fabricated delivered volume, flow success, or confirmation. |
| Two float switches | Discrete low/high inputs only; polarity/switching points/deadband unverified. | Do not display tank percentage. Unknown/contradictory states remain explicit. |
| Pump, relay, ESP32 | Intended parts only; no compatibility, electrical, isolation, load, safety-interlock or commissioning verification. | No command or physical truth exposed as operational. |
| Two SG90 servos / Window A, B | Intended independent window actuators; no position feedback; torque/load unverified; each window identity must remain separate. | A requested PWM/position is not confirmed window position. No shared confirmation for both windows. |
| Camera / ESP32-CAM | Fixed field of view; frame/focus/lighting not validated; hardware not commissioned. | Image evidence is only what was explicitly supplied; camera presence does not prove a valid image or diagnosis. |

## Authentication and scope

- Static source indicates an internal trusted-adapter token for selected authoritative write paths. This does not define a public end-user login, JWT issuance/refresh/logout, role model, or session lifecycle.
- `farm`/`plot` often partition data or simulator resources; they are not authentication and do not establish tenant ownership/authorization.
- No tenant isolation guarantee, public account model, pagination, WebSocket, live notifications, or public device API is asserted here.

## Presentation guidance

Flutter may capture user intent, select an applicable journey, show source/backend statuses, render validated server results, and explain missing inputs. It must not recreate rules, derive unsupported crop/model fallback, turn recommendation into execution, expose internal trusted writes, show simulator mutation as farmer action, or present requested actuator state as physical fact. Error, inconclusive, disabled, unavailable, simulated, and blocked states must remain distinct.
