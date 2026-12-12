# Family I — Reports & Settings

**Machine-Readable Source:** `../design/screen-contracts.json`  
**Production Exposure Approved:** `false` (Development-only interface specification)

## SCR-I01: Scoped Histories & Reports / التقارير والسجلات المحددة بالنطاق

- **Purpose:** View/export scoped unit summaries across pre-planting, telemetry, irrigation accounting, ventilation audits, and disease advisories.
- **Route Proposal:** `/reports`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Farm & unit selected.
- **Authorization Boundaries:** PROPOSED_MOCK_ONLY (G01/G06 export) + local read-only summary.
- **Layout & Components:** `AgriPageHeader`, `AgriStatusBanner`
- **Required Inputs:** reportPeriod, reportScope
- **Validation & Units:** Reports strictly scoped to active (farm, unit) and never mix units.
- **Current Endpoint IDs:** `ep_v1_profiles_crops_get`
- **Proposed Future Contract IDs (G01–G06):** `G01-REPORTS-EXPORT-V1`
- **Data-to-UI Mapping:** `report.scope` -> Farm/unit header; `report.generated_at_utc` -> Timestamp; `report.sections[]` -> Scoped summaries
- **User Interactions:** Select date window; Review summary sections; (G01/Mock) Export report
- **Happy Path:** Displays scoped summary report clearly distinguishing observed vs simulated vs advisory metrics.
- **Required Screen States:**
  - `loading`: Skeleton report sections.
  - `empty`: No records in selected period.
  - `stale`: Indicates snapshot timestamp.
  - `unknown`: Unknown metrics preserved as '--'.
  - `degraded`: Partial report sections marked incomplete.
  - `unsupported`: Remote PDF/CSV export disabled until G01-REPORTS-EXPORT-V1.
  - `offline`: Displays cached scoped snapshot if available.
  - `unauthorized`: 401/403 prevents cross-farm data access.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Localized headings and RTL-safe tabular summary.
- **Negative Acceptance Tests:** Verify switching farm/unit clears prior report view immediately.
- **Definition of Done:** Scoped report isolation verified.

## SCR-I02: Account & Application Settings / الحساب وإعدادات التطبيق
- **R2 binding (takes precedence):** `session.summary` — `UNRESOLVED_FAIL_CLOSED`. Unavailable; no dashboard mutation or evaluation, no inferred wire field.
- **R2 binding (takes precedence):** `app.version` — `LOCAL_UI_STATE_PROPOSED`. local build metadata, not service version

- **Purpose:** Central hub for account status, appearance/language, network/cache, authorized diagnostics, and component management.
- **Route Proposal:** `/settings`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `CURRENT_OBSERVED_BOUNDED_RESPONSE` (`production_exposure_approved=false`)
- **Entry Conditions:** App shell mounted.
- **Authorization Boundaries:** Local navigation hub; sensitive sub-screens enforce role/dev gates.
- **Layout & Components:** `AgriPageHeader`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Read-only hub.
- **Current Endpoint IDs:** `ep_v1_health_get`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `session.summary` -> Signed-in user or Dev Candidate banner; `app.version` -> Build info
- **User Interactions:** Open Language & Theme SCR-I03; Open Network & Cache SCR-I04; Open Diagnostics SCR-I05; Sign Out SCR-A04
- **Happy Path:** Routes cleanly to each settings sub-screen.
- **Required Screen States:**
  - `loading`: NOT_APPLICABLE: Static settings menu + local state.
  - `empty`: NOT_APPLICABLE: Settings groups always present.
  - `stale`: NOT_APPLICABLE: Local settings hub.
  - `unknown`: Unknown session state shows Sign-In prompt.
  - `degraded`: Shows offline/degraded indicator pill if backend unreachable.
  - `unsupported`: Diagnostics / Component screens hidden or badged unless authorized.
  - `offline`: Fully navigable offline.
  - `unauthorized`: Authorized-only tiles gated.
  - `error_and_retry`: Local sign-out/cache error toast if needed.
- **Accessibility & Localization:** 48dp+ list tiles, trailing chevron mirrored in RTL.
- **Negative Acceptance Tests:** Verify farmer role does not see unauthorized engineering/admin mutation actions.
- **Definition of Done:** Settings hub navigation and gating verified.

## SCR-I03: Language (EN/AR) & Theme (Light/Dark) Settings / إعدادات اللغة والمظهر

- **Purpose:** Switch and persist English LTR / Arabic RTL and Light / Dark / System theme independently at any time.
- **Route Proposal:** `/settings/appearance`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** Entered from SCR-I02.
- **Authorization Boundaries:** Local preference only.
- **Layout & Components:** `AgriPageHeader`, `LocaleThemeSelector`
- **Required Inputs:** locale (en|ar), themeMode (light|dark|system)
- **Validation & Units:** Independent persisted keys; changing one never resets the other.
- **Current Endpoint IDs:** None
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `locale` -> Active language; `themeMode` -> Active theme
- **User Interactions:** Toggle Language; Toggle Theme
- **Happy Path:** Live-updates UI directionality and theme immediately without losing route stack.
- **Required Screen States:**
  - `loading`: NOT_APPLICABLE: Synchronous local preference state.
  - `empty`: NOT_APPLICABLE: Fixed options.
  - `stale`: NOT_APPLICABLE: Local state.
  - `unknown`: Corrupted stored key resets safely to default.
  - `degraded`: NOT_APPLICABLE.
  - `unsupported`: NOT_APPLICABLE.
  - `offline`: Works offline.
  - `unauthorized`: NOT_APPLICABLE.
  - `error_and_retry`: Inline warning if storage write fails.
- **Accessibility & Localization:** Immediate RTL/LTR and contrast-verified Light/Dark transition.
- **Negative Acceptance Tests:** Verify toggling EN->AR preserves Dark mode; toggling Light->Dark preserves Arabic.
- **Definition of Done:** 2x2 language x theme independence verified.

## SCR-I04: Network, Help, Privacy & Cache Management / الشبكة والمساعدة والخصوصية وإدارة الذاكرة المؤقتة
- **R2 binding (takes precedence):** `env.contractProfile` — `LOCAL_UI_STATE_PROPOSED`. explicit mock only for execution; no fallback
- **R2 binding (takes precedence):** `cache.entry_count` — `LOCAL_UI_STATE_PROPOSED`. nonnegative count of active scoped local entries

- **Purpose:** Display active contract profile (Mock vs Candidate Live), base URL, TLS status, privacy boundaries, help docs, and manual read-only cache clear.
- **Route Proposal:** `/settings/network-cache`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `CURRENT_OBSERVED_BOUNDED_RESPONSE` (`production_exposure_approved=false`)
- **Entry Conditions:** Entered from SCR-I02.
- **Authorization Boundaries:** Never exposes global TLS bypass; never switches failing live backend to mock automatically.
- **Layout & Components:** `AgriPageHeader`, `SafetyConfirmDialog`, `AgriStatusBanner`
- **Required Inputs:** devProfileSwitch (dev builds only)
- **Validation & Units:** Production/release builds lock contractProfile to live.
- **Current Endpoint IDs:** `ep_v1_health_get`, `ep_v1_integration_status_get`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `env.contractProfile` -> Mock vs Candidate Live pill; `cache.entry_count` -> Cached read-only items
- **User Interactions:** Clear scoped read-only cache; Test backend reachability; View privacy/help notes
- **Happy Path:** Farmer inspects connection mode and clears cached read-only entries safely.
- **Required Screen States:**
  - `loading`: Reachability check spinner.
  - `empty`: Cache count 0 items.
  - `stale`: Shows oldest cached item timestamp.
  - `unknown`: Unknown reachability until ping completes.
  - `degraded`: TLS/certificate warning if invalid cert detected (never bypassed).
  - `unsupported`: Dev mock-profile toggle hidden/disabled in release builds.
  - `offline`: Offline status displayed; Clear Cache still works.
  - `unauthorized`: NOT_APPLICABLE for cache clear.
  - `error_and_retry`: Ping failure displays normalized error + Retry.
- **Accessibility & Localization:** Clear explanation of read-only cache vs non-queued actuation.
- **Negative Acceptance Tests:** Verify no 'Ignore SSL/TLS Errors' toggle exists anywhere.
- **Definition of Done:** TLS integrity and manual profile separation verified.

## SCR-I05: Authorized Diagnostics / التشخيصات المصرح بها
- **R2 binding (takes precedence):** `diagnostics.logs[]` — `LOCAL_UI_STATE_PROPOSED`. redacted status and opaque request ID only; no bodies, tokens or personal data
- **R2 binding (takes precedence):** `components` — `CURRENT_OBSERVED`. Component registry is diagnostics, not authorization.

- **Purpose:** Show redacted client/API diagnostic logs, backend /api/v1/integration/status, and /api/v1/components for authorized support/engineering roles.
- **Route Proposal:** `/settings/diagnostics`
- **Applicable Journeys:** `J3, J6`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** Authorized role (or explicit dev build gate).
- **Authorization Boundaries:** Read-only diagnostics; LogRedactor strips all tokens/headers/images; never exposes trusted-adapter secrets.
- **Layout & Components:** `AgriPageHeader`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Tokens/secrets strictly redacted as [REDACTED].
- **Current Endpoint IDs:** `ep_v1_integration_status_get`, `ep_v1_components_get`, `ep_v1_iot_contracts_get`, `ep_v1_workflow_dependencies_get`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `diagnostics.logs[]` -> Redacted recent HTTP statuses & requestIds; `components` -> Backend component status
- **User Interactions:** Inspect redacted logs; Copy sanitized diagnostic bundle
- **Happy Path:** Authorized engineer reviews redacted request IDs and backend component readiness.
- **Required Screen States:**
  - `loading`: Skeleton diagnostic cards.
  - `empty`: No diagnostic events recorded in session.
  - `stale`: Timestamped backend component snapshot.
  - `unknown`: Unknown component state rendered verbatim.
  - `degraded`: Shows degraded component warnings.
  - `unsupported`: Hidden/blocked for standard Farmer role.
  - `offline`: Local redacted ring buffer remains readable offline.
  - `unauthorized`: 403 / non-authorized role blocked from opening screen.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Monospace LTR formatting for request IDs inside RTL layout.
- **Negative Acceptance Tests:** Verify Bearer tokens and X-Agrisence-Trusted-Adapter-Token never appear unredacted in logs or export.
- **Definition of Done:** Redaction and role gating verified.

## SCR-I06: Proposed Component-Version Management / إدارة إصدارات المكونات المقترحة

- **Purpose:** Future G05 view of model/component versions and reload/rollout governance; read-only/blocked in Wave 1 farmer app.
- **Route Proposal:** `/settings/components`
- **Applicable Journeys:** `J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Authorized admin/engineering role + G05 contract.
- **Authorization Boundaries:** PROPOSED_MOCK_ONLY (G05); current /reload, /models/crops PUT/DELETE, /profiles PUT/DELETE are ENGINEERING_ADMIN_CONFIG_MUTATION and forbidden in farmer UI.
- **Layout & Components:** `AgriPageHeader`, `AgriStatusBanner`
- **Required Inputs:** None (read-only)
- **Validation & Units:** Read-only visibility in Wave 1; mutation endpoints excluded from farmer app.
- **Current Endpoint IDs:** `ep_v1_components_get`, `ep_v1_models_registry_get`
- **Proposed Future Contract IDs (G01–G06):** `G05-COMPONENTS-ROLLOUT-V1`
- **Data-to-UI Mapping:** `components[].version` -> Active version; `components[].status` -> Loaded / Unloaded / Blocked
- **User Interactions:** View active component versions
- **Happy Path:** Displays read-only version inventory and marks G05 rollout governance unavailable in Wave 1.
- **Required Screen States:**
  - `loading`: Skeleton component table.
  - `empty`: No components reported.
  - `stale`: Stale snapshot warning.
  - `unknown`: Unknown version status labeled explicitly.
  - `degraded`: Unloaded model components flagged.
  - `unsupported`: Admin mutation endpoints (/reload, PUT, DELETE) permanently excluded from farmer UI.
  - `offline`: Cached version snapshot read-only.
  - `unauthorized`: Non-admin role receives 403 / access denied.
  - `error_and_retry`: Error banner + Retry.
- **Accessibility & Localization:** Accessible table with localized status pills.
- **Negative Acceptance Tests:** Verify /api/v1/models/reload and DELETE routes are never exposed as farmer buttons.
- **Definition of Done:** Admin mutation exclusion and G05 proposal clarity verified.
