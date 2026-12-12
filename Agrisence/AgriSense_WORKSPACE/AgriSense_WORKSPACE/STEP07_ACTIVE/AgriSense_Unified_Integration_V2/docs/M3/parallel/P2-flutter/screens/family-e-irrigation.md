# Family E — Irrigation

**Machine-Readable Source:** `../design/screen-contracts.json`  
**Production Exposure Approved:** `false` (Development-only interface specification)

## SCR-E01: Water Availability, Safety & Rule 4 Recommendation / توافر المياه والأمان وتوصية الري (Rule 4)
- **R2 binding (takes precedence):** `rule4.recommended_dose` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `irrigation_state.tank_switches` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `irrigation_state.daily_used_litres` — `PRESENTATION_DERIVED`. Display known daily ml / 1000 as litres; missing or invalid → unknown, never zero. Pump accounting is simulation only.

- **Purpose:** Show backend irrigation state, float-switch discrete level (never tank %), safety interlocks, and Rule 4 recommendation separately from actuation.
- **Route Proposal:** `/irrigation/overview`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** Existing cultivation J3 or J6 (blocked on pre-planting J1/J2/J4/J5).
- **Authorization Boundaries:** Candidate GET /api/v1/irrigation/state; recommendation != water delivered.
- **Layout & Components:** `AgriPageHeader`, `IrrigationAccountingCard`, `FreshnessQualityBadge`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Float switches shown strictly as discrete states (low_ok / low_triggered / contradictory / unknown); never percent.
- **Current Endpoint IDs:** `ep_v1_irrigation_state_get`, `ep_v1_workflow_evaluate_post`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `irrigation_state.daily_used_litres` -> Used today (if calibrated); `irrigation_state.tank_switches` -> Discrete float state; `rule4.recommended_dose` -> Advisory dose
- **User Interactions:** Refresh irrigation state; Open SCR-E02 Pump Lifecycle; Open SCR-E03 Accounting
- **Happy Path:** Displays discrete water safety status and backend Rule 4 recommendation clearly separated from physical execution.
- **Required Screen States:**
  - `loading`: Skeleton cards.
  - `empty`: No irrigation recommendations generated yet.
  - `stale`: Stale tank/state timestamp badge.
  - `unknown`: Contradictory or missing float switches render Tank Water State Unknown.
  - `degraded`: Open-field evaluation without simulation opt-in notes advisory/simulation limitation.
  - `unsupported`: Pre-planting journeys J1/J2/J4/J5 block this screen completely.
  - `offline`: Read-only cached irrigation state; action buttons disabled.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Non-color-only safety status; explicit units.
- **Negative Acceptance Tests:** Verify two float switches never render a tank percentage like '50%' or '75%'.
- **Definition of Done:** Discrete float representation and advisory-vs-delivery separation verified.

## SCR-E02: Pump Operation Lifecycle / دورة حياة تشغيل المضخة
- **R2 binding (takes precedence):** `operation.state` — `CURRENT_SOURCE_DERIVED`. Simulation only: operation.status, not hardware.
- **R2 binding (takes precedence):** `operation.expires_at_utc` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.

- **Purpose:** Display pump operation lifecycle states (requested -> authorized -> dispatched -> acknowledged -> confirmed/unknown) with explicit simulation/uncommissioned disclosure.
- **Route Proposal:** `/irrigation/pump-lifecycle`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `SIMULATION_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Existing cultivation J3 or J6.
- **Authorization Boundaries:** Simulation lifecycle routes are SIMULATION_ONLY and excluded from normal farmer production execution; hardware is BLOCKED.
- **Layout & Components:** `AgriPageHeader`, `OperationLifecycleTimeline`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Preserve exact lifecycle state string; requested/dispatched != confirmed.
- **Current Endpoint IDs:** `ep_v1_pump_sim_operations_get`, `ep_v1_pump_sim_operation_by_id_get`, `ep_v1_iot_status_get`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `operation.state` -> Timeline step; `operation.expires_at_utc` -> Expiry countdown; `iot_status.mode` -> Hardware blocked/disabled badge
- **User Interactions:** Inspect operation timeline; Filter operations by state
- **Happy Path:** Shows operation timeline distinguishing requested, dispatched, acknowledged, and confirmed vs unknown.
- **Required Screen States:**
  - `loading`: Skeleton timeline.
  - `empty`: No pump operations recorded.
  - `stale`: Stale operation snapshot badge.
  - `unknown`: Dispatched without confirmation renders 'Physical Confirmation Unknown'.
  - `degraded`: Uncommissioned hardware banner always visible while iot_status.mode=disabled.
  - `unsupported`: Simulation mutation controls disabled in farmer UI.
  - `offline`: Cached read-only operation history.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Timeline direction mirrors in RTL; step states have icon + label.
- **Negative Acceptance Tests:** Verify 'dispatched' never renders a green 'Completed' checkmark.
- **Definition of Done:** Operation timeline preserves state distinctions and simulation disclosure.

## SCR-E03: Reserved, Delivered & Uncertain Water Accounting / محاسبة المياه المحجوزة والمسلّمة وغير المؤكدة
- **R2 binding (takes precedence):** `accounting.uncertain_litres` — `PRESENTATION_DERIVED`. Display known daily ml / 1000 as litres; missing or invalid → unknown, never zero. Pump accounting is simulation only.
- **R2 binding (takes precedence):** `accounting.reserved_litres` — `PRESENTATION_DERIVED`. Display known daily ml / 1000 as litres; missing or invalid → unknown, never zero. Pump accounting is simulation only.
- **R2 binding (takes precedence):** `accounting.delivered_litres` — `PRESENTATION_DERIVED`. Display known daily ml / 1000 as litres; missing or invalid → unknown, never zero. Pump accounting is simulation only.

- **Purpose:** Present water accounting buckets (reserved, confirmed delivered, uncertain/unreconciled) and block litre conversion when YF-S401 is uncalibrated.
- **Route Proposal:** `/irrigation/water-accounting`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `SIMULATION_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Existing cultivation J3 or J6.
- **Authorization Boundaries:** Simulation accounting GET is SIMULATION_READ_ONLY; confirmed-dose POST is TRUSTED_INTERNAL_ADAPTER_ONLY (never exposed to Flutter).
- **Layout & Components:** `AgriPageHeader`, `IrrigationAccountingCard`, `FreshnessQualityBadge`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Uncalibrated pulses shown as raw pulse counts only; never converted to litres.
- **Current Endpoint IDs:** `ep_v1_pump_sim_accounting_get`, `ep_v1_irrigation_state_get`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `accounting.reserved_litres` -> Reserved bucket; `accounting.delivered_litres` -> Confirmed delivered bucket; `accounting.uncertain_litres` -> Uncertain/unreconciled bucket
- **User Interactions:** Inspect accounting breakdown; Inspect flow sensor calibration status
- **Happy Path:** Displays separate reserved, delivered, and uncertain water rows cleanly.
- **Required Screen States:**
  - `loading`: Skeleton accounting rows.
  - `empty`: Zero recorded water cycles yet.
  - `stale`: Stale accounting sync warning.
  - `unknown`: Uncertain volume highlighted when flow sensor unconfirmed.
  - `degraded`: Uncalibrated YF-S401 hides litre totals and displays raw pulses + calibration warning.
  - `unsupported`: Trusted internal write (/api/v1/irrigation/confirmed-dose) never exposed in UI.
  - `offline`: Read-only cached accounting snapshot.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Tabular numbers for all volumes/pulses; clear EN/AR unit labels.
- **Negative Acceptance Tests:** Verify uncalibrated YF-S401 pulses are never displayed as litres.
- **Definition of Done:** Water accounting keeps buckets and calibration state unambiguous.

## SCR-E04: Approved Manual/Scheduled Intent, Stop & Reconciliation / طلب التشغيل اليدوي أو المجدول والإيقاف والمطابقة

- **Purpose:** Present future G02 approved irrigation schedule/manual intent, safe stop request, dose/runtime limits, and reconciliation when commissioned; blocked in Wave 1.
- **Route Proposal:** `/irrigation/schedule-control`
- **Applicable Journeys:** `J6`
- **Feature Availability State:** `BLOCKED` (`production_exposure_approved=false`)
- **Entry Conditions:** Existing greenhouse (or authorized J3) with future G02 + commissioned hardware.
- **Authorization Boundaries:** PROPOSED_MOCK_ONLY + BLOCKED while hardware is uncommissioned and G02 is unapproved.
- **Layout & Components:** `AgriPageHeader`, `SafetyConfirmDialog`, `OperationLifecycleTimeline`, `AgriStatusBanner`
- **Required Inputs:** requestedDoseOrRuntime, commandExpirySeconds
- **Validation & Units:** Positive bounded runtime/dose; requires explicit confirmation modal; no offline queuing.
- **Current Endpoint IDs:** `ep_v1_iot_status_get`
- **Proposed Future Contract IDs (G01–G06):** `G02-PUMP-INTENT-V1`, `G02-PUMP-STOP-V1`
- **Data-to-UI Mapping:** `iot_status.actuation_enabled` -> Hard gate disabling controls when false; `intent.expiry` -> Command TTL
- **User Interactions:** View blocked/commissioning explanation; (Mock profile only) Submit intent or Stop
- **Happy Path:** In live Wave 1, displays clear 'Hardware Not Commissioned / Contract Pending G02' disabled state; in CP02B mock mode, demonstrates confirmation -> requested -> dispatched -> reconciliation.
- **Required Screen States:**
  - `loading`: Skeleton control card.
  - `empty`: No scheduled irrigation intents.
  - `stale`: Block action if telemetry is stale.
  - `unknown`: Show reconciliation prompt if previous command ended in unknown state.
  - `degraded`: Disabled when float-switch interlock triggered.
  - `unsupported`: Disabled in Wave 1 live candidate profile (BLOCKED).
  - `offline`: Hard disabled offline (never queue actuation offline).
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Refusal reason banner + Retry.
- **Accessibility & Localization:** 12dp+ spacing between Stop and Start buttons; >=48dp touch targets.
- **Negative Acceptance Tests:** Verify controls are disabled offline.; Verify controls are disabled when iot_status.actuation_enabled=false.
- **Definition of Done:** Safe intent gating, non-queuing offline rule, and blocked Wave 1 disclosure verified.
