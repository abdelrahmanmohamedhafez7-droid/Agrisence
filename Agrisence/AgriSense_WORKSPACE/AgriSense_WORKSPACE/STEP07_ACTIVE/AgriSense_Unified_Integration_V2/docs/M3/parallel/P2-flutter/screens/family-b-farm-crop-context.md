# Family B — Farm & Crop Context

**Machine-Readable Source:** `../design/screen-contracts.json`  
**Production Exposure Approved:** `false` (Development-only interface specification)

## SCR-B01: Farm Selection / اختيار المزرعة

- **Purpose:** Select active farm scope partition (farm ID + farm timezone) before plot/greenhouse selection.
- **Route Proposal:** `/context/farms`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Bootstrap complete (and G01 membership active when enabled).
- **Authorization Boundaries:** Proposed G01 farm directory; current backend accepts optional farm string partition without tenant auth.
- **Layout & Components:** `AgriPageHeader`, `FarmUnitCard`, `AgriStatusBanner`
- **Required Inputs:** selectedFarmId
- **Validation & Units:** Non-empty trimmed farm_id string matching backend scope rules.
- **Current Endpoint IDs:** `ep_v1_integration_status_get`
- **Proposed Future Contract IDs (G01–G06):** `G01-FARMS-LIST-V1`
- **Data-to-UI Mapping:** `farms[].farm_id` -> Scope identifier; `farms[].timezone` -> Local display timezone
- **User Interactions:** Select farm; Search/filter farms; Refresh list
- **Happy Path:** User selects a farm, updating ContextSelectionState and routing to SCR-B02.
- **Required Screen States:**
  - `loading`: Skeleton list of farm cards.
  - `empty`: Empty state explaining no farms configured.
  - `stale`: Stale pill with timestamp if loaded from scoped read cache.
  - `unknown`: If farm timezone is missing, label timestamps as UTC explicitly.
  - `degraded`: Show warning if unit counts failed to load alongside farm list.
  - `unsupported`: If G01 farm listing unavailable in dev candidate mode, allow explicit dev scope selection banner clearly marked non-auth.
  - `offline`: Allow selecting cached read-only farm snapshot; disable live refresh.
  - `unauthorized`: 401/403 routes to SCR-A04 or shows access denied.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** 48dp+ list cards; clear timezone disclosure in EN/AR.
- **Negative Acceptance Tests:** Verify farm selection clears previous farm's sensor/workflow cache.
- **Definition of Done:** Farm selection isolates downstream scope keys and timezone display.

## SCR-B02: Plot or Greenhouse Selection / اختيار القطعة الحقلية أو الصوبة

- **Purpose:** Select an open_field plot or greenhouse unit, locking downstream environment guards (J1-J3 vs J4-J6).
- **Route Proposal:** `/context/units`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Farm selected on SCR-B01.
- **Authorization Boundaries:** Proposed G01 unit list; sets immutable backend environment enum (open_field | greenhouse).
- **Layout & Components:** `AgriPageHeader`, `FarmUnitCard`, `AgriStatusBanner`
- **Required Inputs:** selectedUnitId, environment (open_field|greenhouse)
- **Validation & Units:** Unit environment must be strictly open_field or greenhouse.
- **Current Endpoint IDs:** `ep_v1_workflow_plan_get`
- **Proposed Future Contract IDs (G01–G06):** `G01-UNITS-LIST-V1`
- **Data-to-UI Mapping:** `units[].plot_id` -> Unit scope ID; `units[].environment` -> Open Field vs Greenhouse badge
- **User Interactions:** Filter Open Field / Greenhouse; Select unit; Choose Pre-Planting vs Existing Cultivation
- **Happy Path:** Selecting an open_field plot routes to J1/J2/J3 and blocks ventilation; selecting a greenhouse routes to J4/J5/J6.
- **Required Screen States:**
  - `loading`: Skeleton cards.
  - `empty`: No plots or greenhouses registered under this farm.
  - `stale`: Stale badge with last sync age.
  - `unknown`: Unknown environment enum blocks navigation into monitoring/ventilation with explicit warning.
  - `degraded`: Show partial device count warning if telemetry metadata omitted.
  - `unsupported`: NOT_APPLICABLE once unit environment is open_field or greenhouse.
  - `offline`: Read-only cached unit list.
  - `unauthorized`: 403 membership mismatch banner.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Distinct icons for Open Field vs Greenhouse + localized text label.
- **Negative Acceptance Tests:** Verify selecting open_field unit disables and blocks /ventilation/* routes.
- **Definition of Done:** Environment selection drives strict route guards across J1-J6.

## SCR-B03: Device & Sensor Presentation / عرض الأجهزة والمستشعرات

- **Purpose:** Show registered sensors, mapping, IoT commissioning mode (disabled vs simulated), and owner hardware limitations.
- **Route Proposal:** `/context/devices`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `CURRENT_OBSERVED_BOUNDED_RESPONSE` (`production_exposure_approved=false`)
- **Entry Conditions:** Farm and unit selected.
- **Authorization Boundaries:** Read-only candidate GETs (/api/v1/iot/status, /api/v1/sensors/registry, /api/v1/sensors/mapping); engineering routes excluded from mutation.
- **Layout & Components:** `AgriPageHeader`, `SensorMetricCard`, `FreshnessQualityBadge`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Read-only view.
- **Current Endpoint IDs:** `ep_v1_iot_status_get`, `ep_v1_sensors_registry_get`, `ep_v1_sensors_mapping_get`
- **Proposed Future Contract IDs (G01–G06):** `G01-DEVICES-LIST-V1`
- **Data-to-UI Mapping:** `iot_status.mode` -> Commissioning badge (disabled=Not Commissioned); `sensors_registry` -> Sensor list + role; `sensors_mapping` -> Unit-to-sensor binding
- **User Interactions:** Inspect sensor specs; Refresh IoT status; Open sensor detail SCR-D03
- **Happy Path:** Displays BME280, BH1750, YF-S401, float switches, MQ135, SG90 servos, ESP32-CAM with explicit hardware/calibration limitations.
- **Required Screen States:**
  - `loading`: Skeleton list.
  - `empty`: No sensors mapped to selected unit.
  - `stale`: Stale timestamp badge.
  - `unknown`: Unmapped sensor type marked Unknown Hardware Role.
  - `degraded`: If iot/status shows mode=disabled or actuation_enabled=false, display clear Hardware Not Commissioned banner.
  - `unsupported`: Mark uncalibrated sensors (flow pulse, MQ135, lux) as non-convertible.
  - `offline`: Read-only cached registry snapshot.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Every limitation pill pairs icon + localized warning text.
- **Negative Acceptance Tests:** Verify mode=disabled never renders an 'Actuation Ready' indicator.
- **Definition of Done:** Device presentation truthfully displays commissioning mode and calibration caveats.

## SCR-B04: Crop-Session Selection / اختيار موسم أو جلسة الزراعة

- **Purpose:** Select existing active cultivation session (J3/J6) or start a new pre-planting evaluation session (J1/J2/J4/J5).
- **Route Proposal:** `/context/crop-sessions`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Unit selected on SCR-B02.
- **Authorization Boundaries:** Proposed G01 session persistence; current workflow uses stateless request + farm/plot scope.
- **Layout & Components:** `AgriPageHeader`, `CropSessionCard`, `AgriStatusBanner`
- **Required Inputs:** selectedSessionId OR newPrePlantingIntent
- **Validation & Units:** Session stage and crop enum preserved untranslated.
- **Current Endpoint IDs:** `ep_v1_profiles_crops_get`, `ep_v1_workflow_plan_get`
- **Proposed Future Contract IDs (G01–G06):** `G01-SESSIONS-LIST-V1`
- **Data-to-UI Mapping:** `sessions[].crop` -> Localized crop name; `sessions[].stage` -> Growth stage badge; `sessions[].journey` -> J1-J6 label
- **User Interactions:** Open existing monitoring session (J3/J6); Start pre-planting evaluation (J1/J2/J4/J5)
- **Happy Path:** Selecting an existing greenhouse session opens SCR-D02 (J6); starting pre-planting opens SCR-B05/SCR-B06.
- **Required Screen States:**
  - `loading`: Skeleton cards.
  - `empty`: No active cultivation sessions; offer Pre-Planting CTA.
  - `stale`: Stale session list badge.
  - `unknown`: Unknown stage renders raw stage code safely with warning.
  - `degraded`: Warn if climate buffer status unavailable.
  - `unsupported`: Disable monitoring action for disabled crops (wheat, maize).
  - `offline`: Cached read-only session list.
  - `unauthorized`: 401/403 routed cleanly.
  - `error_and_retry`: Error + Retry.
- **Accessibility & Localization:** 48dp+ cards; clear J1-J6 intent distinction.
- **Negative Acceptance Tests:** Verify selecting a pre-planting session never navigates to pump/ventilation controls.
- **Definition of Done:** Session routing enforces pre-planting vs existing-cultivation separation.

## SCR-B05: Crop Catalog & Eligibility Browser / دليل المحاصيل وأهلية النماذج
- **R2 binding (takes precedence):** `models_registry` — `CURRENT_OBSERVED`. Configured models only, not loaded or cycle decisions. Enablement is configuration, never authority.
- **R2 binding (takes precedence):** `crops[].greenhouse_supported` — `PRESENTATION_DERIVED`. On demand for one selected crop only: GET by matching id, test greenhouse membership in supported_environments. No cache or list fan-out; missing, malformed or stale → unknown.

- **Purpose:** Browse the 20 crop profiles (18 enabled, 2 archived: wheat/maize; 9 greenhouse-compatible) while keeping catalog eligibility strictly separate from trained-model pipeline availability.
- **Route Proposal:** `/context/crops`
- **Applicable Journeys:** `J1, J2, J4, J5`
- **Feature Availability State:** `CURRENT_OBSERVED_BOUNDED_RESPONSE` (`production_exposure_approved=false`)
- **Entry Conditions:** Farm/unit context or standalone catalog browsing.
- **Authorization Boundaries:** Current observed read-only GET /api/v1/profiles/crops + candidate GET /api/v1/models/registry.
- **Layout & Components:** `AgriPageHeader`, `FarmUnitCard`, `SuitabilityIndicatorCard`, `AgriStatusBanner`
- **Required Inputs:** searchQuery, filterEnvironment (all|open_field|greenhouse)
- **Validation & Units:** Read-only filter; disabled crops cannot be chosen for active recommendation.
- **Current Endpoint IDs:** `ep_v1_profiles_crops_get`, `ep_v1_profiles_crops_by_id_get`, `ep_v1_models_registry_get`, `ep_v1_models_crops_get`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `crops[].crop_id` -> Key; `crops[].enabled` -> Active vs Archived pill; `crops[].greenhouse_supported` -> Environment pill; `models_registry` -> Separate Climate/Disease ML badge (tomato/cucumber only)
- **User Interactions:** Search crops; View crop profile details; Select enabled crop for J1/J4
- **Happy Path:** User views 20 profiles, sees wheat/maize archived, sees 9 greenhouse-enabled profiles, and sees explicit badge showing ML climate/disease pipelines exist ONLY for tomato and cucumber.
- **Required Screen States:**
  - `loading`: Skeleton crop list.
  - `empty`: No crops match filter.
  - `stale`: Stale timestamp if cached.
  - `unknown`: Missing model_registry status displays 'Model Pipeline Status Unknown' rather than assuming support.
  - `degraded`: If /models/registry fails while /profiles/crops succeeds, show catalog with explicit 'ML Pipeline Availability Unavailable' warning.
  - `unsupported`: Archived crops (wheat, maize) and non-ML crops disable ML-only badges cleanly.
  - `offline`: Read-only cached catalog snapshot.
  - `unauthorized`: NOT_APPLICABLE for current dev read-only endpoints; handles 401/403 if gateway-protected.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Two distinct badges on every card: 'Catalog Eligibility' and 'Trained ML Support' — never merged.
- **Negative Acceptance Tests:** Verify greenhouse-compatible catalog crop without ML pipeline does NOT display 'Climate AI Ready'.
- **Definition of Done:** Catalog vs trained-model distinction verified across all 20 profiles.

## SCR-B06: Soil, Site & Supported Weather Input Form / نموذج بيانات التربة والموقع والطقس
- **R2 binding (takes precedence):** `422 detail[]` — `CURRENT_OBSERVED`. Observed array on HTTP 422 only. Accept string or structured array; redact input. Never evaluate to populate.

- **Purpose:** Collect validated soil, growing medium, measurement method, optional weather/coordinates, and planting date/intent inputs for PrePlantingRequest / WorkflowRequest.
- **Route Proposal:** `/context/site-inputs`
- **Applicable Journeys:** `J1, J2, J4, J5`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** Unit selected (open_field or greenhouse); optional crop chosen (J1/J4) or cleared (J2/J5).
- **Authorization Boundaries:** Submits to candidate POST /api/v1/pre-planting/evaluate or /api/v1/workflow/evaluate; no client-side rule computation.
- **Layout & Components:** `AgriPageHeader`, `AgriStatusBanner`
- **Required Inputs:** soil_ph, nitrogen_mg_kg, phosphorus_mg_kg, potassium_mg_kg, soil_moisture_pct, soil_type/growing_medium, weather_source, weather_latitude/longitude, planting_date, planting_intent
- **Validation & Units:** Finite numbers; soil pH 0-14; moisture 0-100%; ISO YYYY-MM-DD planting_date; month 1-12; missing fields omitted (never defaulted to 0).
- **Current Endpoint IDs:** `ep_v1_providers_get`, `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `providers` -> Explicit selectable weather_source options; `422 detail[]` -> Inline field validation errors
- **User Interactions:** Enter soil measurements; Optionally pick weather provider; Submit to backend evaluation
- **Happy Path:** Validated inputs submit to backend and navigate to SCR-C01 (J1/J4) or SCR-C02 (J2/J5).
- **Required Screen States:**
  - `loading`: Disable submit + show evaluating indicator.
  - `empty`: Empty optional fields remain null/omitted in JSON.
  - `stale`: Warn if pre-filled weather data is stale.
  - `unknown`: Unknown weather provider is not silently substituted.
  - `degraded`: If /api/v1/providers unavailable, allow manual weather entry with unverified-manual disclosure.
  - `unsupported`: Hide greenhouse_observations/greenhouse_capability fields when environment == open_field.
  - `offline`: Disable submit CTA with Offline Banner (no offline rule fallback).
  - `unauthorized`: 401/403 prompts SCR-A04.
  - `error_and_retry`: Map HTTP 422 Pydantic loc[] errors to exact localized form fields.
- **Accessibility & Localization:** Labeled inputs with explicit units in EN/AR; error summary announced to screen readers.
- **Negative Acceptance Tests:** Verify blank numeric field sends null/omitted instead of 0.; Verify greenhouse_capability is never sent on open_field.
- **Definition of Done:** Form enforces strict PrePlantingRequest/WorkflowRequest schema rules and maps 422 errors accurately.
