# Family D — Existing-Cultivation Monitoring

**Machine-Readable Source:** `../design/screen-contracts.json`  
**Production Exposure Approved:** `false` (Development-only interface specification)

## SCR-D01: Open-Field Monitoring Dashboard (J3) / لوحة مراقبة الحقل المكشوف

- **Purpose:** Primary dashboard for existing open-field crops showing weather/soil telemetry, optional Rule 4 irrigation summary, optional Rule 5 disease card, and zero greenhouse ventilation UI.
- **Route Proposal:** `/monitoring/open-field`
- **Applicable Journeys:** `J3`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** Unit environment == open_field, active crop session.
- **Authorization Boundaries:** Candidate workflow/monitoring endpoints; ventilation endpoints strictly forbidden.
- **Layout & Components:** `AgriPageHeader`, `SensorMetricCard`, `FreshnessQualityBadge`, `IrrigationAccountingCard`, `CameraInferenceStatusCard`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Display only; missing metrics render '--'.
- **Current Endpoint IDs:** `ep_v1_workflow_monitor_post`, `ep_v1_workflow_evaluate_post`, `ep_v1_irrigation_state_get`, `ep_v1_providers_get`
- **Proposed Future Contract IDs (G01–G06):** `G01-SESSIONS-LIST-V1`, `G04-ALERTS-LIST-V1`
- **Data-to-UI Mapping:** `weather` -> Weather card + provenance; `rule4` -> Independent irrigation advisory card; `disease` -> Independent camera/R5 card
- **User Interactions:** Refresh monitoring snapshot; Drill into SCR-D03/D04; Open Irrigation SCR-E01; Open Disease SCR-G01
- **Happy Path:** Renders open-field weather, soil, irrigation advisory, and crop-health entry cleanly without any greenhouse ventilation UI.
- **Required Screen States:**
  - `loading`: Skeleton dashboard grid.
  - `empty`: No monitoring observations recorded yet.
  - `stale`: Stale badge on cards exceeding cadence threshold.
  - `unknown`: Unknown sensor/irrigation state shown explicitly.
  - `degraded`: If Rule 4 or weather failed, isolate warning to that card while keeping others visible.
  - `unsupported`: Greenhouse climate forecast & Rule 3 ventilation permanently absent (NOT_APPLICABLE for open_field).
  - `offline`: Read-only cached dashboard + Offline Banner.
  - `unauthorized`: 401/403 handled via SCR-A04.
  - `error_and_retry`: Normalized error banner + Retry.
- **Accessibility & Localization:** Responsive 1/2/3-col grid; no ventilation route or tab reachable.
- **Negative Acceptance Tests:** Verify Rule 3 / Window A / Window B widgets NEVER mount in J3.
- **Definition of Done:** J3 dashboard keeps branches isolated and excludes greenhouse ventilation.

## SCR-D02: Greenhouse Monitoring Dashboard (J6) / لوحة مراقبة الصوبة الزراعية

- **Purpose:** Primary dashboard for existing greenhouse crops presenting indoor sensors, 10-min climate forecast status, and strictly separate Rule 3, Rule 4, and Rule 5 branch cards.
- **Route Proposal:** `/monitoring/greenhouse`
- **Applicable Journeys:** `J6`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** Unit environment == greenhouse, active crop session.
- **Authorization Boundaries:** Candidate monitoring endpoints; physical actuation blocked until commissioned.
- **Layout & Components:** `AgriPageHeader`, `SensorMetricCard`, `FreshnessQualityBadge`, `VentilationWindowCard`, `IrrigationAccountingCard`, `CameraInferenceStatusCard`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Never combine R3/R4/R5 or Window A/B into a single status.
- **Current Endpoint IDs:** `ep_v1_workflow_monitor_post`, `ep_v1_workflow_evaluate_post`, `ep_v1_iot_status_get`, `ep_v1_irrigation_state_get`, `ep_v1_models_registry_get`
- **Proposed Future Contract IDs (G01–G06):** `G01-SESSIONS-LIST-V1`, `G04-ALERTS-LIST-V1`
- **Data-to-UI Mapping:** `indoor_sensors` -> BME280/BH1750/MQ135 cards; `climate_forecast` -> 10-min forecast card (tomato/cucumber only); `rule3` -> Separate Rule 3 card; `rule4` -> Separate Rule 4 card; `rule5` -> Separate Rule 5 card
- **User Interactions:** Refresh; Open SCR-D05 Climate & Branches; Open SCR-F01 Ventilation; Open SCR-E01 Irrigation; Open SCR-G01 Camera
- **Happy Path:** Displays independent indoor metrics, climate pipeline status, and separate R3/R4/R5 cards with Window A and Window B clearly distinct.
- **Required Screen States:**
  - `loading`: Skeleton dashboard.
  - `empty`: No greenhouse readings recorded yet; prompt telemetry cadence.
  - `stale`: Readings older than 5-min cadence marked Stale.
  - `unknown`: Unknown Window A/B physical states labeled Unknown.
  - `degraded`: Failure in one branch (e.g. climate model not loaded) leaves R4/R5 unaffected.
  - `unsupported`: Non-tomato/cucumber crops mark climate forecast Unsupported (no fallback).
  - `offline`: Read-only cached snapshot + Offline Banner.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Separate landmark regions for R3, R4, R5, Window A, and Window B.
- **Negative Acceptance Tests:** Verify failure in Rule 3 does not hide or fail Rule 4 or Rule 5.
- **Definition of Done:** J6 dashboard enforces R3/R4/R5 and Window A/B separation across all states.

## SCR-D03: Sensor Detail, Provenance & Freshness / تفاصيل المستشعر والمصدر والحداثة
- **R2 binding (takes precedence):** `sensor.unit` — `CURRENT_SOURCE_DERIVED`. Match feature and source including sensor_id and unit_status; nullable, never assume sensor-wide units.
- **R2 binding (takes precedence):** `sensor.type` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `sensor.last_reading` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `sensor.calibration_status` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.

- **Purpose:** Show detailed metadata, unit, provenance, calibration state, physical hardware caveats (BH1750/BME280/MQ135/YF-S401/float), and latest reading for one sensor.
- **Route Proposal:** `/monitoring/sensors/:sensorId`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** Sensor selected from SCR-B03 or SCR-D01/D02.
- **Authorization Boundaries:** Read-only sensor registry/status inspection.
- **Layout & Components:** `AgriPageHeader`, `SensorMetricCard`, `FreshnessQualityBadge`, `AgriStatusBanner`
- **Required Inputs:** sensorId
- **Validation & Units:** Preserve raw values/units; never convert lux->PPFD/Iglob, MQ135->CO2 ppm, or uncalibrated pulses->litres.
- **Current Endpoint IDs:** `ep_v1_sensors_registry_get`, `ep_v1_sensors_mapping_get`, `ep_v1_iot_status_get`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `sensor.type` -> Hardware model; `sensor.unit` -> Native unit; `sensor.calibration_status` -> Calibrated vs Uncalibrated badge; `sensor.last_reading` -> Value + UTC->local time
- **User Interactions:** Refresh sensor state; Open SCR-D04 history filtered to sensor
- **Happy Path:** Displays exact sensor capabilities, provenance, freshness age, and scientific limitations.
- **Required Screen States:**
  - `loading`: Skeleton detail card.
  - `empty`: No samples received for this sensor.
  - `stale`: Stale warning with exact elapsed duration.
  - `unknown`: Missing calibration or unknown sensor state labeled explicitly.
  - `degraded`: Noisy/out-of-range flagged Suspect.
  - `unsupported`: Unsupported derived conversions explicitly disabled with explanation.
  - `offline`: Read-only cached last reading.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Tabular figures for numbers/timestamps; non-color-only quality badges.
- **Negative Acceptance Tests:** Verify BH1750 detail never displays PPFD or Iglob conversion.; Verify MQ135 never displays true CO2 ppm.
- **Definition of Done:** Sensor caveats and raw-unit preservation verified.

## SCR-D04: Current & Historical Observations / القراءات الحالية والتاريخية

- **Purpose:** Display chronological sensor observations as time-series charts and an accessible tabular view without interpolating missing gaps to zero.
- **Route Proposal:** `/monitoring/history`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Active unit selected.
- **Authorization Boundaries:** Proposed G02 paginated history contract; current backend holds 6-sample climate buffer without public paginated read GET.
- **Layout & Components:** `AgriPageHeader`, `AgriTimeSeriesChart`, `FreshnessQualityBadge`, `AgriStatusBanner`
- **Required Inputs:** timeRange (1h|6h|24h|7d), selectedSeries
- **Validation & Units:** UTC wire timestamps rendered in farm timezone; missing intervals remain visual gaps.
- **Current Endpoint IDs:** `ep_v1_sensors_mapping_get`
- **Proposed Future Contract IDs (G01–G06):** `G02-TELEMETRY-HISTORY-V1`
- **Data-to-UI Mapping:** `series[].timestamp_utc` -> X-axis farm local time; `series[].value` -> Plotted point (null=gap); `series[].quality` -> Point quality marker
- **User Interactions:** Switch time window; Toggle Chart / Accessible Table; Inspect data point tooltip
- **Happy Path:** Displays chart with clear missing-data gaps and toggleable data table.
- **Required Screen States:**
  - `loading`: Chart skeleton.
  - `empty`: No historical samples in selected time range.
  - `stale`: Shows latest sample age banner.
  - `unknown`: Unknown quality points rendered with distinct hollow marker.
  - `degraded`: Partial series gap warning.
  - `unsupported`: Unavailable in live Wave 1 until G02 history GET exists (shows boundary note).
  - `offline`: Cached read-only recent series.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Full accessible table alternative for screen readers; LTR time progression preserved.
- **Negative Acceptance Tests:** Verify null observations create chart gaps rather than plotting 0.
- **Definition of Done:** Time-series & accessible table preserve missing data and timezone accuracy.

## SCR-D05: Climate Prediction & Branch Separation (R3 / R4 / R5) / تنبؤ المناخ وفصل المسارات (R3 / R4 / R5)
- **R2 binding (takes precedence):** `climate.temperature_policy` — `CURRENT_OBSERVED`. Configured policy only; not evidence of a loaded model or actual cycle selection.
- **R2 binding (takes precedence):** `climate.buffer_ready` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `branches.rule5` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `branches.rule4` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `branches.rule3` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.

- **Purpose:** Present the 10-min greenhouse climate forecast requirements (6 samples, 5-min cadence, 10 features, tomato/cucumber only, CatBoost diagnostic vs persistence policy) and separate R3/R4/R5 outputs.
- **Route Proposal:** `/monitoring/climate-branches`
- **Applicable Journeys:** `J6`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** Unit environment == greenhouse.
- **Authorization Boundaries:** Candidate /api/v1/cycle, /api/v1/workflow/evaluate, /api/v1/models/registry; diagnostic CatBoost never labeled as deployed temp forecast.
- **Layout & Components:** `AgriPageHeader`, `AgriTimeSeriesChart`, `FreshnessQualityBadge`, `AgriStatusBanner`
- **Required Inputs:** optional run_climate_cycle intent
- **Validation & Units:** 6 cadenced samples at 5-min spacing; finite physical bounds; tomato/cucumber only.
- **Current Endpoint IDs:** `ep_v1_cycle_post`, `ep_v1_workflow_evaluate_post`, `ep_v1_models_registry_get`, `ep_v1_models_get`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `climate.temperature_policy` -> persistence_fallback vs GRU; `climate.buffer_ready` -> x/6 samples badge; `branches.rule3` -> Ventilation branch card; `branches.rule4` -> Irrigation branch card; `branches.rule5` -> Disease advisory branch card
- **User Interactions:** Inspect 6-sample buffer readiness; Compare R3/R4/R5 independent outcomes
- **Happy Path:** Shows 6/6 cadenced readiness, exact model policy (tomato persistence temp / GRU RH; cucumber 122-feature LightGBM/XGBoost/ET), and independent R3/R4/R5 cards.
- **Required Screen States:**
  - `loading`: Skeleton branch cards.
  - `empty`: Buffer at 0/6 samples — explains 30-min cadence requirement.
  - `stale`: Cadence broken / stale samples invalidate climate inference cleanly.
  - `unknown`: Unloaded model status shown as Unknown/Not Loaded.
  - `degraded`: If climate model fails or buffer <6, R4 irrigation & R5 disease remain independently readable.
  - `unsupported`: Any crop other than tomato or cucumber shows Unsupported Climate Pipeline (no fallback).
  - `offline`: Cached last forecast read-only.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: 422/500 error banner + Retry.
- **Accessibility & Localization:** Three distinct cards for R3, R4, R5 with explicit status icons and localized labels.
- **Negative Acceptance Tests:** Verify tomato diagnostic CatBoost output is never shown as deployed temperature forecast.; Verify unsupported crop never uses tomato/cucumber model.
- **Definition of Done:** Climate policy and R3/R4/R5 branch isolation verified.
