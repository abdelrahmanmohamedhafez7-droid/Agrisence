# AgriSense Flutter Application Architecture (CP02A Specification)

**Checkpoint:** `P2_CP02A_FLUTTER_ARCHITECTURE_AND_DESIGN`  
**Status:** `DEVELOPMENT_ARCHITECTURE_SPECIFICATION` (Not external-team released; no Flutter SDK build executed in CP02A; `lane_accepted=false`, `project_accepted=false`)  
**Pinned Backend Base:** `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (`tree 2857740bc8733b6db5336f855138c854a476c451`)  
**Published CP01-R4 Entry:** `28b9fabcc47a5a9cc627799a7107b39a89ba6f87`

---

## 1. Architectural Principles & Non-Negotiable Boundaries

1. **Backend Scientific & State Authority:** The backend is the sole authority for scientific rules (`R1`–`R5`), crop suitability rankings, climate predictions, disease inference, irrigation dose calculation, ventilation safety interlocks, authorization, and persisted operational state. The Flutter app is strictly a presentation, context-selection, and validated intent-capture client.
2. **Zero Client-Side Scientific Logic:** Flutter must **never** compute `R1`–`R5`, crop rankings, irrigation doses, PPFD/`Iglob` from raw lux, tank percentages from discrete float switches, physical window angles from PWM duty cycle, or CO₂ ppm from MQ135 readings.
3. **Zero Direct Hardware / MQTT / DB Access:** Flutter communicates exclusively over HTTP(S) REST contracts (`API_VERSION 1.2.4` + future approved G01–G06 contracts). It never opens MQTT sockets, serial links, or SQLite/device DB connections.
4. **Feature-First Layered Architecture:** Each domain feature owns its `presentation` (screens, widgets, view-models), `application` (state controllers / notifiers), `domain` (immutable entities, repository interfaces, feature-gate policies), and `data` (DTOs, mappers, live HTTP vs mock adapter implementations).
5. **No Silent Mock Fallback:** Switching between `MockContractProfile` (dev/CP02B) and `LiveBackendProfile` (staging/approved) is an explicit build/environment-time or dev-settings selection. A failing live HTTP request **must** surface an explicit error/offline/degraded state — **never** silently fall back to mock data.
6. **No Simulated Success:** Simulation-only routes (`SIMULATION_LIFECYCLE_ONLY`, `SIMULATION_READ_ONLY`), uncommissioned hardware (`mode="disabled"`), and `requested`/`dispatched` device commands must never be rendered as confirmed physical actuation.
7. **Unpinned SDK & Dependency Policy:** This specification avoids imposing arbitrary unpinned "latest" package versions. The external Flutter implementation team is responsible for selecting, pinning, and documenting their target Flutter SDK version, Dart SDK version, supported platforms (Android/iOS/Web), `pubspec.yaml` constraints, `pubspec.lock`, and CI build toolchain before implementation acceptance.

---

## 2. Coherent Implementation Approach

- **Pattern:** Feature-first clean-ish modularity (`presentation` -> `application` -> `domain` <- `data`).
- **State & DI:** Typed reactive state controllers (e.g., Riverpod `AsyncNotifier` / `Notifier` or equivalent `Bloc`/`ChangeNotifier` behind constructor-injected repository interfaces) with explicit sealed/discriminated UI state unions (`Loading`, `Data`, `Stale`, `Empty`, `Degraded`, `Unsupported`, `Unauthorized`, `Offline`, `Error`) so no screen collapses missing/unknown states into `0` or empty success.
- **Routing:** Declarative typed router (e.g., `go_router` style route tree) with explicit synchronous/async route guards checking: (a) service availability / bootstrap completion, (b) session & membership/role context (when G01 exists), (c) active farm / plot-or-greenhouse / crop-session context, and (d) environment-type eligibility (e.g., rejecting `/ventilation/*` on open-field J1–J3 plots and rejecting control routes on pre-planting J1/J2/J4/J5 sessions).
- **Contract Isolation:** UI screens depend only on `domain` entities and `domain` repository interfaces. DTO JSON parsing happens strictly inside `data/dtos/` + `data/mappers/`, isolating wire format evolution (including future G01–G06 envelopes) from widgets.

---

## 3. Complete Proposed Project Tree

```text
agrisense_flutter/
├── pubspec.yaml                                # External team pins Flutter/Dart SDK & dependencies
├── pubspec.lock                                # External team commits verified dependency lock
├── l10n.yaml                                   # Flutter gen-l10n config (template: app_en.arb)
├── analysis_options.yaml                       # Strict lints (no dynamic implicit casts, unawaited_futures)
├── assets/
│   ├── fonts/                                  # Noto Sans / Noto Sans Arabic or system-verified fallback
│   ├── icons/                                  # Vector agricultural/sensor/window/pump semantic icons
│   ├── illustrations/                          # Onboarding, empty-state, offline/degraded illustrations
│   └── dev_contracts/                          # Dev-only contract fixtures (excluded from prod release flavor)
├── lib/
│   ├── main.dart                               # Thin entrypoint delegating to app/bootstrap.dart
│   ├── app/
│   │   ├── bootstrap.dart                    # Env loading, secure logger init, l10n/theme load, ProviderScope/DI
│   │   ├── agrisense_app.dart                  # MaterialApp.router with independent locale & themeMode
│   │   ├── app_shell.dart                      # Adaptive NavigationBar / NavigationRail + context banner
│   │   ├── router/
│   │   │   ├── app_router.dart                 # Declarative route definitions for all 36 screen IDs
│   │   │   ├── route_guards.dart               # Bootstrap, auth/role, context, open-field vs greenhouse guards
│   │   │   └── route_paths.dart                # Typed route constants matching design/screen-contracts.json
│   │   └── di/
│   │       └── contract_providers.dart         # Binds LiveHttp vs MockDataSource per EnvConfig (never auto-fallback)
│   ├── core/
│   │   ├── config/
│   │   │   ├── env_config.dart                 # Base URL, contractProfile (mock|live), TLS policy, build flavor
│   │   │   └── feature_availability_gate.dart  # Maps endpoint classifications & G01-G06 gates to UI capabilities
│   │   ├── network/
│   │   │   ├── http_client.dart                # Timeout, correlation-id, TLS verification (no global TLS bypass)
│   │   │   ├── auth_interceptor.dart           # Attaches bearer session ONLY when G01 auth is active; never adapter token
│   │   │   ├── error_normalizer.dart           # Maps HTTP 403/404/409/422/429/500/503 + network errors to AppFailure
│   │   │   └── api_contract_headers.dart       # Accept-Language / X-Request-ID; blocks forbidden client headers
│   │   ├── cache/
│   │   │   ├── scoped_read_cache.dart          # Read-only cache keyed by (profile, user, farm, unit, endpoint, params)
│   │   │   └── cache_freshness.dart            # Attaches fetchedAtUtc + ageBadge; never masks stale as fresh
│   │   ├── session/
│   │   │   ├── session_state.dart              # Unauthenticated, DevAnonymousCandidate, Authenticated(G01), Expired
│   │   │   ├── context_selection_state.dart    # Selected Farm -> Unit (open_field|greenhouse) -> Device -> CropSession
│   │   │   └── preferences_store.dart          # Persisted independent language (en|ar) & theme (light|dark|system)
│   │   ├── logging/
│   │   │   ├── diagnostic_logger.dart          # Structured logs with ring buffer for authorized diagnostics
│   │   │   └── log_redactor.dart               # Strips tokens, auth headers, private GPS/image payloads, PII
│   │   ├── formatting/
│   │   │   ├── unit_formatter.dart             # Explicit unit rendering; preserves null -> "--" (never 0)
│   │   │   ├── timestamp_formatter.dart        # Parses UTC ISO-8601 wire timestamps; displays farm timezone + age
│   │   │   └── enum_mapper.dart                # Maps known backend enums to ARB labels; safe unknown-enum fallback
│   │   ├── theme/
│   │   │   ├── app_theme.dart                  # Builds light & dark ThemeData from semantic color/type tokens
│   │   │   ├── color_tokens.dart               # Verified WCAG contrast semantic palette (Light & Dark)
│   │   │   ├── typography_tokens.dart          # EN/AR scale, tabular figures for telemetry & timestamps
│   │   │   └── spacing_tokens.dart             # 4dp grid, 48x48dp min touch targets, radius, elevation
│   │   ├── accessibility/
│   │   │   └── semantics_helpers.dart          # Screen-reader labels pairing icon+text+color; RTL directionality
│   │   └── widgets/
│   │       ├── agri_page_header.dart           # Context breadcrumb, freshness pill, environment badge
│   │       ├── sensor_metric_card.dart         # Value + unit + provenance + freshness + quality indicator
│   │       ├── freshness_quality_badge.dart    # Live / Stale / Unknown / Degraded / Uncalibrated non-color-only badge
│   │       ├── time_series_chart_card.dart     # Accessible chart + data table toggle for screen readers
│   │       ├── suitability_badge.dart          # Rule 1/2 suitability & limitation chip
│   │       ├── operation_timeline.dart         # requested -> authorized -> dispatched -> acknowledged -> confirmed/unknown
│   │       ├── state_placeholders.dart         # Skeleton, Empty, Offline, Unauthorized, Unsupported, Refusal banners
│   │       └── safety_confirm_dialog.dart      # Typed intent confirmation & unavailable-action modal
│   ├── features/
│   │   ├── bootstrap_onboarding/               # SCR-A01..A05: splash, first-run locale/theme, onboarding, auth, membership
│   │   ├── farm_context/                       # SCR-B01..B07: farm, plot/greenhouse, device, crop session, catalog, soil/weather forms
│   │   ├── pre_planting/                       # SCR-C01..C03: J1/J4 selected crop, J2/J5 ranked alternatives, suitability details
│   │   ├── cultivation_monitoring/             # SCR-D01..D05: J3/J6 dashboards, sensor detail, history, climate prediction, R3/R4/R5 split
│   │   ├── irrigation/                         # SCR-E01..E05: water availability, R4 advice, pump lifecycle, water accounting, schedule/stop
│   │   ├── ventilation/                        # SCR-F01..F04: Window A, Window B, separate histories, interlocks/weather dwell
│   │   ├── camera_disease/                     # SCR-G01..G04: capture request, upload/receipt, R5 inference lifecycle, history
│   │   ├── automation_alerts/                  # SCR-H01..H05: automation status, scheduler jobs, alerts/incidents, notification prefs
│   │   └── reports_settings/                   # SCR-I01..I06: reports, settings, locale/theme, network/help, cache, diagnostics, components
│   └── l10n/
│       ├── app_en.arb                          # English LTR ARB template
│       └── app_ar.arb                          # Arabic RTL ARB translation
├── test/
│   ├── core/                                   # Error normalizer, redactor, freshness, unit/timestamp formatters, cache isolation
│   ├── design/                                 # Contrast invariants, light/dark parity, 2x2 locale x theme widget tests
│   ├── safety/                                 # Window A/B independence, pre-plant no-actuation, open-field no-vent, upload!=diagnosis
│   └── features/                               # Controller & widget state tests for all 9 screen families
└── integration_test/
    ├── journey_j1_to_j6_flow_test.dart         # End-to-end flows against MockContractProfile (CP02B)
    └── navigation_guards_test.dart             # Guard enforcement across J1-J6 and unauthenticated states
```

---

## 4. Module Responsibilities and Boundaries

| Module | Exact Responsibility | Strict Boundary (Must NOT Do) |
|---|---|---|
| **App Bootstrap** (`app/bootstrap.dart`) | Loads compile-time `EnvConfig`, restores persisted `language` and `themeMode` independently, initializes `DiagnosticLogger` with `LogRedactor`, probes `/api/v1/health` and `/api/v1/integration/status`, and mounts DI scope. | Never skips TLS validation; never blocks language/theme selection behind backend availability; never loads hardcoded admin/adapter tokens. |
| **Navigation & Route Guards** (`app/router/`) | Resolves declarative routes for `SCR-A01`..`SCR-I06`. Guards block `/ventilation/*` when active unit `environment == open_field`, block actuation/control routes on pre-planting journeys (`J1`, `J2`, `J4`, `J5`), and gate G01-dependent screens when unauthenticated. | Guards never rewrite backend decisions or silently redirect an unauthorized action into a mock screen. |
| **Theme & Localization** (`core/theme/`, `l10n/`) | Applies independent `Locale('en')`/`Locale('ar')` and `ThemeMode.light`/`ThemeMode.dark`, enforces `Directionality` (LTR/RTL) and tabular numbers, and renders human-localized strings for UI chrome while keeping HTTP enum wires untranslated. | Never translates backend enum values sent in requests; never mixes theme selection with language selection. |
| **Environment Config** (`core/config/env_config.dart`) | Holds immutable environment profile (`mockContract`, `devCandidateLive`, `stagingApproved`), base URI, timeouts, and build-flavor flags (`kReleaseMode` forbids dev mock overrides unless explicitly configured in non-prod QA). | Never embeds `AGRISENSE_TRUSTED_ADAPTER_TOKEN` or server secrets; never allows global `badCertificateCallback => true`. |
| **HTTP Transport** (`core/network/http_client.dart`) | Executes typed JSON & multipart requests with connect/read timeouts, `X-Request-ID`, `Accept-Language`, and standard platform certificate validation. | Never retries non-idempotent POST actuation/operation requests automatically; never queues physical actuation offline. |
| **Typed Request/Response DTOs** (`features/*/data/dtos/`) | Mirrors pinned schemas (`PrePlantingRequest`, `WorkflowRequest`, `ReadingIn`, `IrrigationStateIn`, `ConfirmedIrrigationIn`, `InitializeVentIn`, `EvaluateVentIn`, `CycleVentSafetyIn`, `ObserveVentSafetyIn`, `CreatePumpOperationIn`, `TransitionPumpOperationIn`, `CreateVentOperationIn`, `TransitionVentIn`, `ActivateOverrideIn`, `ReleaseOverrideIn`, etc.) with strict `unknown_field` preservation and `null`-safe parsing (`json['field'] as num?` without `?? 0`). | Never coerces missing numbers to `0`; never drops unknown enum strings silently (maps to `UnknownBackendEnum(raw)`). |
| **Domain Entities** (`features/*/domain/entities/`) | Pure Dart immutable value objects representing farms, units, sensors with provenance/freshness, suitability results, separate `Rule3VentilationOutcome` / `Rule4IrrigationOutcome` / `Rule5DiseaseOutcome`, separate `WindowChannelState(A)` and `WindowChannelState(B)`, and `OperationLifecycleState`. | Contains zero Flutter `BuildContext`, zero `dart:convert` JSON keys, and zero scientific rule formulas. |
| **Repository Interfaces** (`features/*/domain/repositories/`) | Abstract contracts (`HealthRepository`, `CropCatalogRepository`, `PrePlantingRepository`, `WorkflowRepository`, `TelemetryRepository`, `IrrigationRepository`, `VentilationRepository`, `DiseaseRepository`, `AutomationAlertsRepository`, `AuthSessionRepository`). | Screens/controllers never depend on HTTP clients or mock JSON files directly. |
| **State Management** (`features/*/application/`) | Manages `AsyncValue`/sealed UI states (`Loading`, `Data`, `Stale`, `Empty`, `Degraded`, `Unsupported`, `Unauthorized`, `Offline`, `Error`), cancellation on unit/farm switch, and explicit manual refresh. | Never merges independent `Rule3`, `Rule4`, `Rule5`, or `WindowA`/`WindowB` futures into one ambiguous boolean. |
| **Session & Authorization Presentation** (`core/session/`) | Tracks session lifecycle (`DevCandidateNoPublicAuth`, `G01Authenticated`, `SessionExpired`) and active scope (`farm_id`, `unit_id`, `device_id`, `crop_session_id`), showing clear authorization/role barriers when G01 is absent or returns `401`/`403`. | Never presents `farm`/`plot` query parameters as tenant security; never shows trusted-adapter internal endpoints in farmer UI. |
| **Scoped Read-Only Cache** (`core/cache/`) | Caches **read-only** `GET` snapshots keyed by `(contractProfile, userId, farmId, unitId, endpointId, canonicalQuery)`. Invalidates completely on logout, user switch, or profile switch. Annotates every cached payload with `fetchedAtUtc` and staleness threshold. | **Never** caches `POST`/`PUT`/`DELETE` mutations; **never** queues offline control commands; **never** displays stale cache as live. |
| **Mock / Live Profile Selection** (`app/di/contract_providers.dart`) | Binds either `MockContractAdapter` (for CP02B contract testing) or `LiveHttpAdapter` at DI assembly based on explicit `EnvConfig.contractProfile`. | **Never** wraps `LiveHttpAdapter` with `catch (_) => MockContractAdapter`. Failure on live stays an explicit failure. |
| **Feature Availability Gates** (`core/config/feature_availability_gate.dart`) | Combines static endpoint classification (`CURRENT_OBSERVED_BOUNDED`, `CURRENT_SOURCE_CANDIDATE`, `SIMULATION_ONLY`, `PROPOSED_MOCK_ONLY`, `BLOCKED`, `NOT_APPLICABLE`) with runtime capability metadata (`/api/v1/integration/status`, `/api/v1/models/registry`, `/api/v1/iot/status`) to enable, badge, or disable features cleanly. | Never unlocks production-unapproved routes as live production actions; never lets a client flag override a backend refusal. |
| **Error Normalization** (`core/network/error_normalizer.dart`) | Maps Pydantic `HTTPValidationError` (`detail[]` field paths), HTTP `401`/`403`/`404`/`409`/`422`/`429`/`500`/`503`, timeouts, TLS failures, and socket offline states into localized, user-actionable `AppFailure` types while retaining diagnostic `requestId`. | Never hides HTTP `403` trusted-adapter blocks or `422` validation details behind generic "Success" or empty screens. |
| **Accessibility** (`core/accessibility/`) | Enforces semantic labels, minimum `48x48dp` interactive targets, WCAG AA/AAA text contrast, non-color-only state cues (icon + label + color), RTL mirrorable directional icons vs non-mirrored charts/timestamps, and accessible tabular fallback for charts. | Never conveys safety, staleness, unknown state, or refusal using color alone. |
| **Logging & Diagnostic Redaction** (`core/logging/`) | Captures structured client telemetry (route transitions, `endpoint_id`, HTTP status, latency, `requestId`, normalized failure code) in a bounded local ring buffer viewable only on Authorized Diagnostics (`SCR-I06`). | `LogRedactor` always scrubs `Authorization`, `X-Agrisence-Trusted-Adapter-Token`, cookies, tokens, passwords, and raw user image bytes before storage or export. |

---

## 5. Adapter Boundary Proposal (Illustrative Pseudocode Only)

> **PROPOSAL / PSEUDOCODE ONLY — NOT VERIFIED FLUTTER SOURCE:** The snippets below illustrate the proposed architectural boundary for the external Flutter team and are not compiled or executed in CP02A.

```dart
// PROPOSED ILLUSTRATIVE PSEUDOCODE — NOT VERIFIED FLUTTER SOURCE

enum ContractProfile { mockContract, liveCandidateBackend }

enum FeatureAvailabilityState {
  currentObservedBoundedResponse,
  currentSourceBackedCandidate,
  simulationOnly,
  proposedMockOnly,
  blocked,
  notApplicable,
}

/// Pure domain repository — screens and controllers depend ONLY on this interface.
abstract interface class PrePlantingRepository {
  Future<SuitabilityAssessment> evaluateSelectedCrop(PrePlantingInput input);
  Future<RankedCropsAssessment> rankAlternatives(PrePlantingInput input);
}

/// DI binding: explicit selection, NEVER automatic fallback from live to mock.
PrePlantingRepository buildPrePlantingRepository(EnvConfig config, HttpClient http, MockFixtureLoader mocks) {
  switch (config.contractProfile) {
    case ContractProfile.mockContract:
      return MockPrePlantingRepository(mocks); // CP02B explicit dev/mock contract profile
    case ContractProfile.liveCandidateBackend:
      return LivePrePlantingRepository(http); // Failure propagates as AppFailure; NEVER falls back to mocks
  }
}

/// Live adapter handles DTO parsing without coercing missing values to 0 or hiding errors.
final class LivePrePlantingRepository implements PrePlantingRepository {
  LivePrePlantingRepository(this._http);
  final HttpClient _http;

  @override
  Future<SuitabilityAssessment> evaluateSelectedCrop(PrePlantingInput input) async {
    final response = await _http.postJson('/api/v1/pre-planting/evaluate', body: input.toWireJson());
    // Throws normalized AppFailure on 4xx/5xx/offline — NEVER caught to substitute mock data.
    return PrePlantingResponseDto.fromJson(response.jsonBody).toDomain();
  }

  @override
  Future<RankedCropsAssessment> rankAlternatives(PrePlantingInput input) async {
    final response = await _http.postJson('/api/v1/workflow/evaluate', body: input.toRankingWorkflowJson());
    return WorkflowResponseDto.fromJson(response.jsonBody).toRankedDomain();
  }
}
```

---

## 6. External Team Implementation Obligations

Before any future Flutter build can progress past design review (`CP02A`), the external Flutter team must provide and verify:
1. Exact pinned `flutter --version`, `dart --version`, and target OS SDK versions (Android min/target SDK, iOS deployment target, Web browser targets if applicable).
2. Complete `pubspec.yaml` and committed `pubspec.lock` with license/security review.
3. Passing unit, widget (`2 languages x 2 themes`), safety-invariant, and contract-adapter tests in CI.
4. Explicit environment-profile configuration demonstrating zero hardcoded tokens, zero global TLS bypass, and zero silent mock fallback in release/staging profiles.
