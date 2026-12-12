# Family H — Automation & Alerts

**Machine-Readable Source:** `../design/screen-contracts.json`  
**Production Exposure Approved:** `false` (Development-only interface specification)

## SCR-H01: Monitoring, Automation & Scheduler Status / حالة المراقبة والأتمتة والجدولة

- **Purpose:** Present automation scheduler state, durable job history (G02), and safe pause/stop intent presentation.
- **Route Proposal:** `/automation/status`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Existing cultivation J3 or J6.
- **Authorization Boundaries:** PROPOSED_MOCK_ONLY for durable scheduler/pause (G02); reads candidate /api/v1/integration/status & /api/v1/iot/status.
- **Layout & Components:** `AgriPageHeader`, `OperationLifecycleTimeline`, `SafetyConfirmDialog`, `AgriStatusBanner`
- **Required Inputs:** pauseReason (optional)
- **Validation & Units:** Pause/stop requires explicit confirmation dialog.
- **Current Endpoint IDs:** `ep_v1_integration_status_get`, `ep_v1_iot_status_get`
- **Proposed Future Contract IDs (G01–G06):** `G02-AUTOMATION-STATUS-V1`, `G02-SCHEDULER-JOBS-V1`, `G02-AUTOMATION-PAUSE-V1`
- **Data-to-UI Mapping:** `scheduler.state` -> Running / Paused / Unavailable; `jobs[]` -> Job run timeline; `iot_status.mode` -> Commissioning badge
- **User Interactions:** Inspect job runs; (G02/Mock) Request safe automation pause/stop
- **Happy Path:** Displays scheduler job history and safe pause intent flow (disabled in live Wave 1 until G02).
- **Required Screen States:**
  - `loading`: Skeleton status + job list.
  - `empty`: No scheduled jobs recorded.
  - `stale`: Stale heartbeat warning.
  - `unknown`: Missed scheduler heartbeat -> 'Scheduler State Unknown'.
  - `degraded`: Partial subsystem health notice.
  - `unsupported`: Pause/scheduler mutation disabled in Wave 1 live candidate profile until G02.
  - `offline`: Read-only cached status; pause/resume disabled.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Clear pause/stop confirmation modal with >=48dp targets.
- **Negative Acceptance Tests:** Verify pause intent cannot be queued offline.
- **Definition of Done:** Scheduler status and safe pause gating verified.

## SCR-H02: Alerts, Incidents, Acknowledgement & Resolution / التنبيهات والحوادث والإقرار والحل

- **Purpose:** List farm/unit alerts and incidents with severity, UTC->local timestamps, acknowledgement, and resolution lifecycle.
- **Route Proposal:** `/alerts/incidents`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Unit context selected.
- **Authorization Boundaries:** PROPOSED_MOCK_ONLY (G04 required); no silent alert dismissal.
- **Layout & Components:** `AgriPageHeader`, `AlertIncidentCard`, `AgriStatusBanner`
- **Required Inputs:** severityFilter, acknowledgementNote
- **Validation & Units:** Severity icon + text always paired; acknowledgement records actor + timestamp.
- **Current Endpoint IDs:** None
- **Proposed Future Contract IDs (G01–G06):** `G04-ALERTS-LIST-V1`, `G04-ALERTS-ACK-V1`, `G04-ALERTS-RESOLVE-V1`
- **Data-to-UI Mapping:** `alerts[].severity` -> Critical/High/Medium/Low badge; `alerts[].status` -> Open/Acknowledged/Resolved; `alerts[].created_at_utc` -> Farm-tz timestamp
- **User Interactions:** Filter by severity; Acknowledge alert (G04/Mock); Mark resolved (G04/Mock)
- **Happy Path:** Displays active incidents, allows acknowledging/resolving under G04/Mock profile, and preserves audit trail.
- **Required Screen States:**
  - `loading`: Skeleton alert cards.
  - `empty`: No active alerts or incidents.
  - `stale`: Stale alert feed warning.
  - `unknown`: Unknown severity defaults to High-attention neutral warning.
  - `degraded`: Notification delivery failure flagged on incident card.
  - `unsupported`: Disabled/unavailable badge in live Wave 1 until G04 backend exists.
  - `offline`: Cached read-only alerts; ack/resolve disabled.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Non-color-only severity badges (shape/icon + text + contrast).
- **Negative Acceptance Tests:** Verify ack/resolve disabled in live Wave 1 without G04 and disabled offline.
- **Definition of Done:** Alert lifecycle, non-color-only severity, and G04 gate verified.

## SCR-H03: Notification Preferences & Provider Delivery Status / تفضيلات الإشعارات وحالة مزودي التوصيل

- **Purpose:** Configure alert delivery channels and surface explicit provider unavailability / delivery failures (no assumed FCM/WebSocket).
- **Route Proposal:** `/alerts/preferences`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Authenticated G01/G04 session (or settings view).
- **Authorization Boundaries:** PROPOSED_MOCK_ONLY (G04 required); FCM/WebSockets not established in Wave 1.
- **Layout & Components:** `AgriPageHeader`, `AgriStatusBanner`
- **Required Inputs:** channelToggles (in_app|sms|push), minimumSeverity
- **Validation & Units:** No live push token claimed without G04 provider registration.
- **Current Endpoint IDs:** None
- **Proposed Future Contract IDs (G01–G06):** `G04-NOTIF-PREFS-V1`
- **Data-to-UI Mapping:** `channels[].provider_status` -> Available / Unavailable / Delivery Failed; `preferences` -> Saved channel switches
- **User Interactions:** Inspect provider availability; (G04/Mock) Update channel preferences
- **Happy Path:** Displays honest provider status and preference toggles (disabled in live Wave 1 until G04).
- **Required Screen States:**
  - `loading`: Skeleton toggles.
  - `empty`: No external notification providers configured.
  - `stale`: Stale preference sync notice.
  - `unknown`: Unconfirmed delivery channel state marked Unknown.
  - `degraded`: Delivery failure count/reason displayed explicitly.
  - `unsupported`: Push/FCM/WebSocket marked Unavailable in Wave 1.
  - `offline`: Read-only view; saving disabled.
  - `unauthorized`: 401/403 handled cleanly.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** 48dp+ switch rows with explicit channel descriptions.
- **Negative Acceptance Tests:** Verify app never claims live push notifications work when G04 is absent.
- **Definition of Done:** Honest notification provider disclosure verified.
