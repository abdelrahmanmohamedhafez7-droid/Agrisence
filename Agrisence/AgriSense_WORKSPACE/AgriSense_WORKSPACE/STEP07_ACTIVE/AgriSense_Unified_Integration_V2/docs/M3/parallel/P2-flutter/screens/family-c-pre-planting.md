# Family C — Pre-Planting Journeys

**Machine-Readable Source:** `../design/screen-contracts.json`  
**Production Exposure Approved:** `false` (Development-only interface specification)

## SCR-C01: Selected-Crop Suitability Assessment (J1 & J4) / تقييم ملاءمة المحصول المختار

- **Purpose:** Render backend Rule 1 + weather/greenhouse context + Rule 2 suitability output for a selected crop without actuation.
- **Route Proposal:** `/pre-planting/selected`
- **Applicable Journeys:** `J1, J4`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** environment in {open_field, greenhouse}, scenario=plant_selected_crop, crop != null.
- **Authorization Boundaries:** Candidate POST endpoints; advisory only; NEVER exposes pump or window actuation.
- **Layout & Components:** `AgriPageHeader`, `SuitabilityIndicatorCard`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Backend response rendered verbatim; missing values shown as '--'.
- **Current Endpoint IDs:** `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post`
- **Proposed Future Contract IDs (G01–G06):** `G06-PREPLANT-PERSIST-V1`
- **Data-to-UI Mapping:** `suitability` -> Verdict badge; `limiting_factors` -> Reason list; `safety` -> Pre-plant non-actuation note
- **User Interactions:** Inspect suitability breakdown; Open SCR-C03 Details; Adjust inputs on SCR-B06
- **Happy Path:** Displays backend suitability verdict, seasonal warnings, and explicit Advisory-Only banner.
- **Required Screen States:**
  - `loading`: AgriLoadingSkeleton cards.
  - `empty`: If backend returns no limiting factors, show 'No limiting factors reported' without inventing details.
  - `stale`: Show evaluation timestamp + inputs snapshot age.
  - `unknown`: Unknown verdict string renders raw backend status with warning.
  - `degraded`: Show partial context notice if weather resolution failed during evaluation.
  - `unsupported`: Unsupported/archived crop renders backend rejection clearly without fallback crop.
  - `offline`: Cached prior evaluation read-only; re-evaluate disabled.
  - `unauthorized`: 401/403 handled via SCR-A04.
  - `error_and_retry`: 422/500 error banner + Retry.
- **Accessibility & Localization:** Non-color-only verdict icons + RTL/LTR layout; zero actuation buttons in DOM.
- **Negative Acceptance Tests:** Verify zero pump/ventilation action buttons exist on J1 and J4.
- **Definition of Done:** J1/J4 selected-crop output renders truthfully with zero actuation affordances.

## SCR-C02: Ranked Crop Alternatives (J2 & J5) / المقارنة والبدائل المرتبة للمحاصيل

- **Purpose:** Render backend-ranked crop recommendations when no crop was pre-selected (scenario=recommend_crop).
- **Route Proposal:** `/pre-planting/ranked`
- **Applicable Journeys:** `J2, J5`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** scenario=recommend_crop, crop=null.
- **Authorization Boundaries:** Candidate POST endpoints; backend owns ranking; zero client-side sorting/filtering overrides.
- **Layout & Components:** `AgriPageHeader`, `SuitabilityIndicatorCard`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Preserve server rank order verbatim.
- **Current Endpoint IDs:** `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post`
- **Proposed Future Contract IDs (G01–G06):** `G06-PREPLANT-PERSIST-V1`
- **Data-to-UI Mapping:** `recommendations[]` -> Ordered rank list; `recommendations[].crop` -> Localized crop name; `recommendations[].score` -> Backend score
- **User Interactions:** Tap ranked crop to open SCR-C03; Re-run with edited inputs
- **Happy Path:** Displays ranked crops in backend order with separate ML-pipeline availability chips.
- **Required Screen States:**
  - `loading`: Skeleton list.
  - `empty`: Empty ranking state ('No suitable crops matched constraints') with edit-inputs CTA.
  - `stale`: Timestamped cached result pill.
  - `unknown`: Unknown rank field handled safely.
  - `degraded`: Weather fallback/unavailable notice if weather provider failed.
  - `unsupported`: Disabled crops never synthetically inserted.
  - `offline`: Cached ranking snapshot read-only.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Clear rank numbers (1, 2, 3...) + score + model support distinction.
- **Negative Acceptance Tests:** Verify client never re-sorts or fabricates rankings when backend returns empty list.
- **Definition of Done:** Backend ranking order and pre-plant non-actuation invariants verified.

## SCR-C03: Suitability Details, Reasons & Limitations / تفاصيل الملاءمة والأسباب والقيود العلمية
- **R2 binding (takes precedence):** `region_trust` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `limitations[]` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `factor_checks[]` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.

- **Purpose:** Show detailed soil/climate factor evaluations, season/region trust provenance, and scientific disclaimers for any pre-planting result.
- **Route Proposal:** `/pre-planting/details`
- **Applicable Journeys:** `J1, J2, J4, J5`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** Pre-planting evaluation result selected from SCR-C01 or SCR-C02.
- **Authorization Boundaries:** Read-only drilldown of backend pre-planting payload.
- **Layout & Components:** `AgriPageHeader`, `SuitabilityIndicatorCard`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** No user inputs.
- **Current Endpoint IDs:** `ep_v1_profiles_crops_by_id_get`, `ep_v1_pre_planting_evaluate_post`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `factor_checks[]` -> Parameter vs optimal range rows; `region_trust` -> Trusted farm_locations vs caller-declared unverified label; `limitations[]` -> Scientific limitations
- **User Interactions:** Expand factor checks; Compare against crop profile thresholds
- **Happy Path:** Farmer inspects why a crop scored suitable/conditional/unsuitable plus region trust provenance.
- **Required Screen States:**
  - `loading`: Skeleton detail sections.
  - `empty`: Empty factor list message.
  - `stale`: Displays parent evaluation timestamp.
  - `unknown`: Unverified caller-declared month/region explicitly labeled 'Unverified Caller Input'.
  - `degraded`: Missing weather factors labeled '-- (unavailable)'.
  - `unsupported`: Displays explicit note if crop lacks climate/disease ML pipeline.
  - `offline`: Works from cached parent evaluation.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Profile detail fetch error banner + Retry.
- **Accessibility & Localization:** Structured table accessible to screen readers in LTR/RTL.
- **Negative Acceptance Tests:** Verify caller-declared region is never labeled as verified farm geography.
- **Definition of Done:** Detailed reasons, provenance, and limitations render accurately with zero actuation.
