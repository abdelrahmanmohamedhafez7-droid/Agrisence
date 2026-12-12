# Family A — Application Bootstrap & Onboarding

**Machine-Readable Source:** `../design/screen-contracts.json`  
**Production Exposure Approved:** `false` (Development-only interface specification)

## SCR-A01: Splash & Service Availability / شاشة البداية وتوافر الخدمة

- **Purpose:** Check local preferences and probe backend /api/v1/health and /api/v1/integration/status before routing.
- **Route Proposal:** `/bootstrap/splash`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `CURRENT_OBSERVED_BOUNDED_RESPONSE` (`production_exposure_approved=false`)
- **Entry Conditions:** App cold start or manual environment reset.
- **Authorization Boundaries:** Public/dev bootstrap candidate; no G01 token required for /api/v1/health; never triggers silent mock fallback.
- **Layout & Components:** `AgriLoadingSkeleton`, `AgriStatusBanner`, `LocaleThemeSelector`
- **Required Inputs:** EnvConfig.baseUrl, EnvConfig.contractProfile
- **Validation & Units:** Connect timeout <=10s; baseUrl must be HTTPS in non-local staging/approved profiles.
- **Current Endpoint IDs:** `ep_v1_health_get`, `ep_v1_integration_status_get`
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `health.status` -> Service readiness badge; `health.version` -> Footer contract version; `integration.component_registry` -> Component diagnostics (not authorization)
- **User Interactions:** Tap Retry on failed probe; Switch to Offline Read-Only Mode if cached snapshot exists
- **Happy Path:** Cold start probes /api/v1/health (200) and /api/v1/integration/status (200), then routes to SCR-A02 (first run) or SCR-A04/SCR-B01.
- **Required Screen States:**
  - `loading`: Show brand header + AgriLoadingSkeleton while health check executes.
  - `empty`: NOT_APPLICABLE: Bootstrap probe either returns health JSON or fails with connection error.
  - `stale`: NOT_APPLICABLE: Live startup probe is never served from stale cache as fresh readiness.
  - `unknown`: If status field is unrecognized, display Unknown Service Status warning badge.
  - `degraded`: If /api/v1/integration/status shows partial/unloaded ML models, route forward with degraded capability flags.
  - `unsupported`: If API major version mismatches pinned contract, block live actions with upgrade-required banner.
  - `offline`: Show Offline Banner; allow browsing scoped read-only cache only if prior snapshot exists.
  - `unauthorized`: If staging gateway returns 401/403 before health, route to SCR-A04 Sign-In gate.
  - `error_and_retry`: Display normalized AppFailure + Request ID + Retry button; never auto-switch to mocks.
- **Accessibility & Localization:** EN LTR / AR RTL centered logo + accessible status announcement; works in Light/Dark without color-only cues.
- **Negative Acceptance Tests:** Verify live /api/v1/health 503 does NOT silently switch to mock fixtures.; Verify language/theme load prior to network call.
- **Definition of Done:** Splash resolves health/capability state cleanly in 2x2 matrix and enforces explicit retry on network error.

## SCR-A02: First-Run Language & Theme Setup / إعداد اللغة والمظهر لأول مرة

- **Purpose:** Allow farmer to choose English/Arabic and Light/Dark/System independently before entering workflows.
- **Route Proposal:** `/bootstrap/preferences`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** First launch or persisted preferences missing.
- **Authorization Boundaries:** Local device preference only; no backend call or auth required.
- **Layout & Components:** `AgriPageHeader`, `LocaleThemeSelector`
- **Required Inputs:** selectedLocale (en|ar), selectedThemeMode (light|dark|system)
- **Validation & Units:** Only supported locales (en, ar) and theme modes persisted locally.
- **Current Endpoint IDs:** None
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `selectedLocale` -> App locale & LTR/RTL directionality; `selectedThemeMode` -> Material ThemeMode
- **User Interactions:** Select English or العربية; Select Light, Dark, or System; Tap Continue
- **Happy Path:** User selects Arabic + Dark, previews immediate RTL dark layout, persists settings, and advances to SCR-A03.
- **Required Screen States:**
  - `loading`: NOT_APPLICABLE: Local synchronous/SharedPreferences initialization.
  - `empty`: NOT_APPLICABLE: Two fixed locale choices and three theme choices always present.
  - `stale`: NOT_APPLICABLE: Local UI preference.
  - `unknown`: If stored preference string is corrupted, reset cleanly to en + system.
  - `degraded`: NOT_APPLICABLE: Offline-capable local screen.
  - `unsupported`: NOT_APPLICABLE: Both EN/AR and Light/Dark are always supported.
  - `offline`: Fully functional offline.
  - `unauthorized`: NOT_APPLICABLE: Pre-auth local preference screen.
  - `error_and_retry`: If local storage write fails, show inline persistence warning and allow session continuation.
- **Accessibility & Localization:** 48dp+ radio cards; immediate Directionality flip on locale tap; WCAG contrast verified in both themes.
- **Negative Acceptance Tests:** Verify changing language does not overwrite themeMode.; Verify changing themeMode does not overwrite language.
- **Definition of Done:** 2x2 combinations persist across simulated app restart without altering each other.

## SCR-A03: Product & Safety Onboarding / التعريف بالمنصة وحدود السلامة

- **Purpose:** Communicate six-journey scope, advisory vs actuation boundaries, sensor limitations, and uncommissioned hardware status.
- **Route Proposal:** `/bootstrap/onboarding`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `CURRENT_SOURCE_BACKED_CANDIDATE` (`production_exposure_approved=false`)
- **Entry Conditions:** First run after SCR-A02 or opened from Help.
- **Authorization Boundaries:** Local educational gate; no mutation endpoints.
- **Layout & Components:** `AgriPageHeader`, `AgriStatusBanner`
- **Required Inputs:** acknowledgedSafetyDisclosure (bool)
- **Validation & Units:** User acknowledgment boolean persisted locally.
- **Current Endpoint IDs:** None
- **Proposed Future Contract IDs (G01–G06):** None
- **Data-to-UI Mapping:** `acknowledgedSafetyDisclosure` -> Enables Continue CTA
- **User Interactions:** Swipe onboarding pages; Acknowledge advisory/safety limits; Continue to SCR-A04 or SCR-B01
- **Happy Path:** Farmer reads J1-J6 capabilities, non-actuation disclosure, and continues.
- **Required Screen States:**
  - `loading`: NOT_APPLICABLE: Static localized onboarding content.
  - `empty`: NOT_APPLICABLE: Bundled localized copy.
  - `stale`: NOT_APPLICABLE: Static content.
  - `unknown`: NOT_APPLICABLE: No dynamic telemetry.
  - `degraded`: NOT_APPLICABLE: Works independently of backend.
  - `unsupported`: NOT_APPLICABLE: Static educational screen.
  - `offline`: Fully readable offline.
  - `unauthorized`: NOT_APPLICABLE: Pre-auth educational step.
  - `error_and_retry`: Local persistence warning only if acknowledgment write fails.
- **Accessibility & Localization:** Readable step indicators in LTR/RTL; screen-reader traversal of each safety boundary.
- **Negative Acceptance Tests:** Verify onboarding does not imply physical pump/window actuation is commissioned.
- **Definition of Done:** Onboarding renders localized safety boundaries cleanly across EN/AR and Light/Dark.

## SCR-A04: Sign-In, Logout & Session Expiry Gate / تسجيل الدخول وحالة الجلسة

- **Purpose:** Present proposed G01 authentication, token refresh failure, logout, and explicit dev-candidate anonymous banner when G01 is absent.
- **Route Proposal:** `/auth/session`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Auth required in staging/prod profile or 401/session-expired event.
- **Authorization Boundaries:** PROPOSED_MOCK_ONLY until G01 auth is implemented; never embeds static adapter or admin credentials.
- **Layout & Components:** `AgriPageHeader`, `AgriStatusBanner`, `SafetyConfirmDialog`
- **Required Inputs:** usernameOrPhone, password
- **Validation & Units:** Non-empty credentials; password masked; zero token logging.
- **Current Endpoint IDs:** None
- **Proposed Future Contract IDs (G01–G06):** `G01-AUTH-LOGIN-V1`, `G01-AUTH-LOGOUT-V1`, `G01-AUTH-REFRESH-V1`
- **Data-to-UI Mapping:** `session.status` -> Signed-in / Expired / Dev-No-Auth banner; `session.expires_at_utc` -> Farm-tz expiry hint
- **User Interactions:** Submit sign-in (disabled in live candidate mode until G01 exists); Sign out (clears scoped cache)
- **Happy Path:** In MockContractProfile (CP02B), submits G01-AUTH-LOGIN-V1 and routes to SCR-A05; in live candidate mode without G01, disables login with clear unavailable notice.
- **Required Screen States:**
  - `loading`: Disable submit button and show inline spinner during auth request.
  - `empty`: NOT_APPLICABLE: Credential inputs always rendered.
  - `stale`: NOT_APPLICABLE: Session state is evaluated live.
  - `unknown`: If session status is ambiguous after refresh, treat as unauthenticated and require re-auth.
  - `degraded`: If refresh endpoint fails 5xx, warn user without dropping unsaved read-only draft.
  - `unsupported`: In live Wave 1 backend without G01, explicitly state public auth is not yet available.
  - `offline`: Disable sign-in CTA with Offline Banner.
  - `unauthorized`: HTTP 401/403 displays localized invalid-credentials or session-expired message.
  - `error_and_retry`: Normalized error banner with Retry; clears sensitive field on 401.
- **Accessibility & Localization:** Autofill hints, password visibility toggle >=48dp, localized error announcements.
- **Negative Acceptance Tests:** Verify logout clears ScopedReadCache completely.; Verify live mode never uses X-Agrisence-Trusted-Adapter-Token.
- **Definition of Done:** Sign-in/expiry state machine implemented and disabled cleanly when G01 live contract is absent.

## SCR-A05: Proposed Membership & Role Selection / اختيار العضوية والدور الوظيفي

- **Purpose:** Display user farm memberships and RBAC role scopes (Farmer, Agronomist, Technician) once G01 is active.
- **Route Proposal:** `/auth/membership`
- **Applicable Journeys:** `J1, J2, J3, J4, J5, J6`
- **Feature Availability State:** `PROPOSED_MOCK_ONLY` (`production_exposure_approved=false`)
- **Entry Conditions:** Authenticated G01 session with >=1 membership.
- **Authorization Boundaries:** PROPOSED_MOCK_ONLY; farm/plot query params in current backend are scope partitions only, not RBAC.
- **Layout & Components:** `AgriPageHeader`, `FarmUnitCard`, `AgriStatusBanner`
- **Required Inputs:** selectedMembershipId, selectedRole
- **Validation & Units:** Single active membership selection.
- **Current Endpoint IDs:** None
- **Proposed Future Contract IDs (G01–G06):** `G01-MEMBERSHIPS-V1`
- **Data-to-UI Mapping:** `memberships[].farm_name` -> Card title; `memberships[].role` -> Localized role chip (wire enum preserved)
- **User Interactions:** Select membership; Switch role if multi-role; Continue to SCR-B01
- **Happy Path:** User picks farm membership and transitions to SCR-B01 with active tenant/role scope.
- **Required Screen States:**
  - `loading`: AgriLoadingSkeleton cards.
  - `empty`: Show 'No farm memberships assigned' empty state with support instructions.
  - `stale`: Show cache age pill if displaying last membership list.
  - `unknown`: Unknown backend role maps to read-only restricted display.
  - `degraded`: Warn if role permissions list partially loaded; default least privilege.
  - `unsupported`: Disabled/unavailable badge in Wave 1 live candidate profile until G01.
  - `offline`: Read-only cached memberships only if already signed in.
  - `unauthorized`: 401 redirects to SCR-A04.
  - `error_and_retry`: Error banner + Retry button.
- **Accessibility & Localization:** Role badges use icon + text + contrast; RTL trailing chevron flips cleanly.
- **Negative Acceptance Tests:** Verify unknown role never elevates privileges to admin/engineering actions.
- **Definition of Done:** Role selection enforces least-privilege defaults and clears downstream unit cache on switch.
