# Family F — Greenhouse Ventilation

**Machine-Readable Source:** `../design/screen-contracts.json`  
**Production Exposure Approved:** `false` (Development-only interface specification)

## SCR-F01: Greenhouse Ventilation Overview & Weather/Dwell Constraints / نظرة عامة على تهوية الصوبة وقيود الطقس والتشغيل
- **R2 binding (takes precedence):** `window_b` — `CURRENT_SOURCE_DERIVED`. Simulation only; require farm and plot, group projection. Independent lane; absent → unknown. Never infer position from PWM.
- **R2 binding (takes precedence):** `window_a` — `CURRENT_SOURCE_DERIVED`. Simulation only; require farm and plot, group projection. Independent lane; absent → unknown. Never infer position from PWM.
- **R2 binding (takes precedence):** `weather_safety` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `dwell_constraint` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.

- **Purpose:** Summarize Rule 3 ventilation advisory, weather/rain/wind interlocks, minimum dwell constraints, and independent Window A and Window B summary cards.
- **Route Proposal:** `/ventilation/overview`
- **Applicable Journeys:** `J6`
- **Feature Availability State:** `SIMULATION_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Unit environment == greenhouse AND existing cultivation J6 (HARD BLOCKED on J1-J5).
- **Authorization Boundaries:** Simulation-read candidate /api/v1/vent-simulation/state; hardware BLOCKED; never accessible in open_field.
- **Layout & Components:** `AgriPageHeader`, `VentilationWindowCard`, `FreshnessQualityBadge`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Window A and Window B rendered as two distinct cards; PWM never shown as physical angle.
- **Current Endpoint IDs:** `ep_v1_vent_sim_state_get`, `ep_v1_iot_status_get`, `ep_v1_workflow_evaluate_post`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `window_a` -> Independent Window A card; `window_b` -> Independent Window B card; `dwell_constraint` -> Dwell timer; `weather_safety` -> Rain/wind interlock status
- **User Interactions:** Open Window A SCR-F02; Open Window B SCR-F03; Inspect Interlocks SCR-F04
- **Happy Path:** Displays Rule 3 summary, weather/dwell constraints, and two separate cards for Window A and Window B.
- **Required Screen States:**
  - `loading`: Skeleton two-window layout.
  - `empty`: No ventilation evaluations recorded yet.
  - `stale`: Stale vent state badge.
  - `unknown`: Missing position feedback displays 'Physical Position Unknown'.
  - `degraded`: Missing outdoor wind/rain sensor triggers weather safety unknown warning.
  - `unsupported`: HARD BLOCKED on open_field plots (J1-J3) and pre-planting (J4/J5).
  - `offline`: Read-only cached summary; controls disabled.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Two separate semantic landmarks for Window A and Window B in LTR/RTL.
- **Negative Acceptance Tests:** Verify open_field plot cannot mount or navigate to SCR-F01.
- **Definition of Done:** Window A/B separation and open-field hard block verified.

## SCR-F02: Window A Independent Control & Lifecycle / التحكم المستقل ودورة حياة النافذة أ

- **Purpose:** Present Window A's independent requested target, confirmed vs unknown physical position, dwell state, and separate lifecycle history.
- **Route Proposal:** `/ventilation/window-a`
- **Applicable Journeys:** `J6`
- **Feature Availability State:** `BLOCKED` (`production_exposure_approved=false`)
- **Entry Conditions:** Greenhouse J6 context.
- **Authorization Boundaries:** Simulation lifecycle read/evaluate only in Wave 1; physical SG90 actuator BLOCKED; proposed G02 intent disabled.
- **Layout & Components:** `AgriPageHeader`, `VentilationWindowCard`, `OperationLifecycleTimeline`, `SafetyConfirmDialog`, `AgriStatusBanner`
- **Required Inputs:** windowId=window_a (immutable), requestedTargetPct (mock/G02 only)
- **Validation & Units:** Requested target != confirmed physical position; PWM duty != physical angle.
- **Current Endpoint IDs:** `ep_v1_vent_sim_state_get`, `ep_v1_vent_sim_operation_by_id_get`, `ep_v1_iot_status_get`
- **Proposed Future Contract IDs (G01–G06):** `G02-VENT-INTENT-V1`
- **Data-to-UI Mapping:** `window_a.requested_target` -> Requested position; `window_a.confirmed_position` -> Confirmed or Unknown; `window_a.history[]` -> Window A only timeline
- **User Interactions:** Inspect Window A history; View blocked/commissioning gate
- **Happy Path:** Shows Window A state and history completely isolated from Window B.
- **Required Screen States:**
  - `loading`: Skeleton Window A card.
  - `empty`: No Window A operations recorded.
  - `stale`: Stale Window A state badge.
  - `unknown`: No position encoder -> 'Physical Position Unknown (Commanded Only)'.
  - `degraded`: Interlock/dwell active notice.
  - `unsupported`: Blocked on open_field or pre-planting; blocked in live Wave 1 hardware.
  - `offline`: Read-only cached Window A state.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Explicit 'Window A / النافذة أ' heading; never shares status with Window B.
- **Negative Acceptance Tests:** Verify Window A request never mutates Window B displayed state.
- **Definition of Done:** Window A isolation and requested-vs-confirmed clarity verified.

## SCR-F03: Window B Independent Control & Lifecycle / التحكم المستقل ودورة حياة النافذة ب

- **Purpose:** Present Window B's independent requested target, confirmed vs unknown physical position, dwell state, and separate lifecycle history.
- **Route Proposal:** `/ventilation/window-b`
- **Applicable Journeys:** `J6`
- **Feature Availability State:** `BLOCKED` (`production_exposure_approved=false`)
- **Entry Conditions:** Greenhouse J6 context.
- **Authorization Boundaries:** Simulation lifecycle read-only in Wave 1; physical SG90 actuator BLOCKED; proposed G02 intent disabled.
- **Layout & Components:** `AgriPageHeader`, `VentilationWindowCard`, `OperationLifecycleTimeline`, `SafetyConfirmDialog`, `AgriStatusBanner`
- **Required Inputs:** windowId=window_b (immutable), requestedTargetPct (mock/G02 only)
- **Validation & Units:** Requested target != confirmed physical position; PWM duty != physical angle.
- **Current Endpoint IDs:** `ep_v1_vent_sim_state_get`, `ep_v1_vent_sim_operation_by_id_get`, `ep_v1_iot_status_get`
- **Proposed Future Contract IDs (G01–G06):** `G02-VENT-INTENT-V1`
- **Data-to-UI Mapping:** `window_b.requested_target` -> Requested position; `window_b.confirmed_position` -> Confirmed or Unknown; `window_b.history[]` -> Window B only timeline
- **User Interactions:** Inspect Window B history; View blocked/commissioning gate
- **Happy Path:** Shows Window B state and history completely isolated from Window A.
- **Required Screen States:**
  - `loading`: Skeleton Window B card.
  - `empty`: No Window B operations recorded.
  - `stale`: Stale Window B state badge.
  - `unknown`: No position encoder -> 'Physical Position Unknown (Commanded Only)'.
  - `degraded`: Interlock/dwell active notice.
  - `unsupported`: Blocked on open_field or pre-planting; blocked in live Wave 1 hardware.
  - `offline`: Read-only cached Window B state.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Explicit 'Window B / النافذة ب' heading; never shares status with Window A.
- **Negative Acceptance Tests:** Verify Window B request never alters Window A history.
- **Definition of Done:** Window B isolation and requested-vs-confirmed clarity verified.

## SCR-F04: Interlocks, Refusal Reasons & Requested-vs-Confirmed Audit / الأقفال الوقائية وأسباب الرفض وتدقيق الحالة المؤكدة
- **R2 binding (takes precedence):** `refusal_reasons[]` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `overrides[]` — `CURRENT_SOURCE_DERIVED`. Simulation only; require farm and plot; not authority.
- **R2 binding (takes precedence):** `interlocks[]` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.

- **Purpose:** Detail active weather/safety interlocks, engineering overrides (read-only), refusal codes, and requested vs confirmed/unknown comparison for Window A and Window B.
- **Route Proposal:** `/ventilation/interlocks`
- **Applicable Journeys:** `J6`
- **Feature Availability State:** `SIMULATION_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Greenhouse J6 context.
- **Authorization Boundaries:** Simulation-read GETs (/vent-simulation/overrides, /vent-simulation/state); override mutation routes are SIMULATION_LIFECYCLE_ONLY and hidden from farmer execution.
- **Layout & Components:** `AgriPageHeader`, `AlertIncidentCard`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Display exact refusal reasons and override expiry UTC->local.
- **Current Endpoint IDs:** `ep_v1_vent_sim_overrides_get`, `ep_v1_vent_sim_override_by_id_get`, `ep_v1_vent_sim_state_get`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `interlocks[]` -> Active interlock badges; `refusal_reasons[]` -> Localized refusal explanations; `overrides[]` -> Active read-only engineering overrides
- **User Interactions:** Filter Window A vs Window B audit entries; Inspect refusal reason details
- **Happy Path:** Shows clear side-by-side Requested vs Confirmed/Unknown state table and active interlocks.
- **Required Screen States:**
  - `loading`: Skeleton audit table.
  - `empty`: No active interlocks or refusals recorded.
  - `stale`: Stale interlock snapshot warning.
  - `unknown`: Unknown physical feedback explicitly flagged in audit column.
  - `degraded`: Weather sensor unavailable triggers fail-safe interlock warning.
  - `unsupported`: Blocked on open_field J1-J3 and pre-planting J4/J5.
  - `offline`: Read-only cached interlock audit.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Icon + localized text for every refusal; accessible table in EN/AR.
- **Negative Acceptance Tests:** Verify farmer UI cannot activate or release engineering overrides.
- **Definition of Done:** Interlocks, refusal reasons, and requested-vs-confirmed audit verified.
