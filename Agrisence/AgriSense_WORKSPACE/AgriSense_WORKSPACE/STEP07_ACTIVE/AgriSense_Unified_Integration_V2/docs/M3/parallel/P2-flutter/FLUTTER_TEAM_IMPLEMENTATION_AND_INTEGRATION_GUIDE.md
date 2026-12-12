# AgriSense Flutter Team — Implementation, Integration and Delivery Guide

**Package version:** `0.1.0` — **Development interface handoff candidate.** Not approved for production. Not evidence that a Flutter application has been implemented.
**Document status:** `DEVELOPMENT_INTERFACE_HANDOFF_CANDIDATE` (`lane_accepted=true` for this development handoff only; `project_accepted=false`, `external_team_released=false`).
**Acceptance status: bounded independent P2 review passed.** This development handoff is ready for owner-controlled delivery after the required General Central interface review. See `CP04_ACCEPTANCE.json`. Live integration and the overall project are NOT ACCEPTED; no production approval or external release is implied.
**Document revision:** `0.1.0` — the consolidated team handover edition (supersedes every earlier draft of this guide).
**API contract version:** `1.2.4` · OpenAPI `3.1.0` · `48` paths · `56` OpenAPI operations + `1` schema-hidden route = `57` mounted backend routes · **`0` approved for production UI exposure** · `27` proposed `G01`–`G06` contracts, all `PROPOSED_MOCK_ONLY`.

**You can start today.** The mock, the contracts, the design system, the 40 screen contracts and the journeys are all in this package. Everything that depends on a backend that does not exist yet is marked as such, field by field, and fails closed rather than guessing.

---

## Who this guide is for

A Flutter engineering team that has **no access to the issuing conversation or to any internal evidence directory**. Everything you need to build, test, demo and hand over the application is written here or referenced to a file inside this package. If a statement needs a source, the source file is named in the same paragraph.

## What this guide is not

- It is not a claim that the backend is finished, deployed, secured or production-approved. Several backend contracts are proposed and mock-only; several current routes are untyped; none is approved for production UI exposure.
- It is not an implemented Flutter application. No Dart code in this guide has been compiled, and no Flutter build was run by the issuing lane.
- It is not a substitute for the owner's approval. Shared-contract changes and production exposure belong to General Central and the owner.

## How to use this guide

1. Read **A** once. It explains the agricultural product, the six journeys, the rules the backend owns, and the exact milestone status you are allowed to assume.
2. Work through **B** and **C** to stand up a project whose structure, theming and bilingual behaviour are already decided.
3. Implement screens from **D**. Each of the 40 screens is a contract with acceptance criteria, not a sketch.
4. Wire data with **E**. It defines which routes you may call, which you may not, and how every failure must look.
5. Develop against the mock using **F**. The mock is the only backend you have; it is deliberate, deterministic and honest about what it simulates.
6. Execute **G** in order, satisfy **H** before you call anything delivered, and treat **I** as the list of things that are genuinely not decided.

**Authority order when documents disagree:** `design/screen-contracts.json` and `contracts/*.json` (machine-readable) → `contracts/openapi-current.json` (the pinned backend surface) → this guide → family documents in `screens/`. If this guide contradicts a machine-readable contract, the contract wins and the divergence is a defect to report (see §I.6), not something to decide locally.

---

## Table of contents

- [A. Product, science and architecture](#a-product-science-and-architecture)
  - [A.1 What AgriSense is](#a1-what-agrisense-is) · [A.2 The three axes of every flow](#a2-the-three-axes-of-every-flow) · [A.3 The six journeys](#a3-the-six-journeys)
  - [A.4 The five backend rules](#a4-the-five-backend-rules) · [A.5 Milestone status you may rely on](#a5-milestone-status-you-may-rely-on) · [A.6 Evidence classes](#a6-evidence-classes)
  - [A.7 Crop catalogue versus model coverage](#a7-crop-catalogue-versus-model-coverage) · [A.8 Scientific limits](#a8-scientific-limits) · [A.9 Who owns what](#a9-who-owns-what)
- [B. Flutter setup from zero](#b-flutter-setup-from-zero)
  - [B.1 What you receive](#b1-what-you-receive) · [B.2 Toolchain](#b2-toolchain) · [B.3 Project creation](#b3-project-creation) · [B.4 Source tree](#b4-source-tree)
  - [B.5 State, routing and transport](#b5-state-routing-and-transport) · [B.6 Environment configuration](#b6-environment-configuration) · [B.7 Session presentation](#b7-session-presentation)
  - [B.8 Running the mock](#b8-running-the-mock) · [B.9 Command reference](#b9-command-reference) · [B.10 Tests](#b10-tests)
- [C. Design system, theming and bilingual UI](#c-design-system-theming-and-bilingual-ui)
  - [C.1 Colour tokens](#c1-colour-tokens) · [C.2 Type, spacing, shape, elevation](#c2-type-spacing-shape-elevation) · [C.3 Components and states](#c3-components-and-states)
  - [C.4 Charts, tables and banners](#c4-charts-tables-and-banners) · [C.5 Arabic RTL and English LTR](#c5-arabic-rtl-and-english-ltr) · [C.6 Accessibility](#c6-accessibility)
- [D. Screen-by-screen implementation contracts (40 screens)](#d-screen-by-screen-implementation-contracts-40-screens)
- [E. API integration](#e-api-integration)
  - [E.1 The Flutter API surface is 23 routes, not 25](#e1-the-flutter-api-surface-is-23-routes-not-25) · [E.2 Current route table](#e2-current-route-table) · [E.3 Proposed contracts](#e3-proposed-contracts)
  - [E.4 DTO rules](#e4-dto-rules) · [E.5 Sequences and asynchronous operations](#e5-sequences-and-asynchronous-operations) · [E.6 Errors, retries and reconciliation](#e6-errors-retries-and-reconciliation)
  - [E.7 Offline read-only cache](#e7-offline-read-only-cache) · [E.8 Security and diagnostics](#e8-security-and-diagnostics) · [E.9 Versioning and compatibility](#e9-versioning-and-compatibility)
- [F. Mock-first development](#f-mock-first-development)
- [G. Ordered team implementation plan](#g-ordered-team-implementation-plan)
- [H. Mandatory team handover](#h-mandatory-team-handover)
- [I. Remaining gaps and the approval process](#i-remaining-gaps-and-the-approval-process)
- [Appendix 1 — Arabic RTL quick start and glossary](#appendix-1--arabic-rtl-quick-start-and-glossary)
- [Appendix 2 — Document map and source pins](#appendix-2--document-map-and-source-pins)
- [Appendix 3 — Commands you must be able to run](#appendix-3--commands-you-must-be-able-to-run)

---

## A. Product, science and architecture

### A.1 What AgriSense is

AgriSense is a precision-agriculture advisory and monitoring product for two physical settings: **open-field plots** and **controlled greenhouses**. It evaluates soil and climate conditions, ranks crops, advises on irrigation, evaluates greenhouse ventilation safety, and offers confidence-bounded disease guidance from leaf images.

The product is advisory by design. In the pinned backend, the hardware is recorded but **not commissioned**: `mode="disabled"`, `actuation_enabled=false` (`GET /api/v1/iot/status`, observed). Nothing in this package authorizes energizing a pump, opening a window or turning on a light.

**Users.** The farmer-facing application serves an owner or farm operator who selects a farm, a unit (open-field plot or greenhouse) and a crop session, then works through monitoring, pre-planting advice, irrigation, ventilation (greenhouse only), camera diagnosis, alerts and reports. Authorized engineering users operate elsewhere — on the engineering GUI and internal adapters, not in this application. No administrative, engineering or internal-adapter route is part of your surface (§E.1).

### A.2 The three axes of every flow

Every journey is one point on three axes. Get these three wrong and the screen is wrong even if the pixels are right.

| Axis | Values | What it decides |
|---|---|---|
| Environment | `open_field` · `greenhouse` | Ventilation exists only for `greenhouse`. Open-field units must never see a ventilation screen, route or button. |
| Lifecycle | pre-planting · existing cultivation | Pre-planting is advisory only. No irrigation intent, no stop, no window command. |
| Intent | selected crop · ranked alternatives | `plant_selected_crop` evaluates one chosen crop; `recommend_crop` returns a server-ordered list. The client never ranks, never re-orders, never filters the ranking. |

### A.3 The six journeys

| Journey | Environment | Lifecycle | Intent | Ordered screens | What it must prove |
|---|---|---|---|---|---|
| `J1` | open field | pre-planting | selected crop | A01 → B01 → B02 → B05 → B06 → C01 → C03 | persistence is the only side effect; irrigation and ventilation are absent |
| `J2` | open field | pre-planting | ranked alternatives | A01 → B01 → B02 → B06 → C02 → C03 | the ranking is rendered exactly as received |
| `J3` | open field | existing cultivation | monitoring | A01 → B01 → B02 → B04 → D01 → D03 → D04 → E01 → G01 → G02 → G03 → H02 | open field never vents; irrigation advice is advisory unless explicitly simulated |
| `J4` | greenhouse | pre-planting | selected crop | A01 → B01 → B02 → B05 → B06 → C01 → C03 | greenhouse, still no actuation before cultivation |
| `J5` | greenhouse | pre-planting | ranked alternatives | A01 → B01 → B02 → B06 → C02 → C03 | greenhouse ranking; catalogue flag ≠ model support |
| `J6` | greenhouse | existing cultivation | monitoring | A01 → B01 → B02 → B03 → B04 → D02 → D03 → D04 → D05 → E01 → E02 → E03 → E04 → F01 → F02 → F03 → F04 → G01 → G02 → G03 → G04 → H01 → H02 → H03 → I01 | rules 3, 4 and 5 stay independent; Window A and Window B stay independent |

Routes, guards and the journey-to-screen matrix are in §D.0 and in `design/journey-screen-map.json`.

**Invariants that hold in every journey, on every build:** pre-planting is advisory only and exposes no actuation; open-field units must never see a ventilation screen, route or button; Window A and Window B stay independent; a receipt is never labelled a diagnosis; unknown is never zero; no client-side science is permitted. A build that violates one of these is not a partial delivery — it is a wrong delivery.

### A.4 The five backend rules

| Rule | Name | Owner | Client responsibility |
|---|---|---|---|
| `R1` | Soil and environment baseline suitability | backend | render the returned assessment, its limiting factors and its units verbatim |
| `R2` | Crop suitability verdict / ranked alternatives | backend | render verdict, score, rank order and caveats; never recompute |
| `R3` | Greenhouse ventilation advisory and weather/dwell safety | backend | greenhouse only; show advisory, dwell and refusal reasons; never open a window on a client decision |
| `R4` | Irrigation water recommendation | backend | show the recommendation, its basis and its uncertainty; never convert it into a command |
| `R5` | Disease guidance (confidence-bounded, advisory) | backend | show label, confidence, and limitations; never present as a certified diagnosis or a prescription |

**No client-side science.** No rule engine, no threshold table, no dose calculation, no ranking, no interpolation, no unit conversion beyond display formatting, no “helpful” re-derivation of a value the backend did not send. If the backend does not send it, the screen shows it as unavailable.

### A.5 Milestone status you may rely on

Taken from the pinned plan (`docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` §2.1, §6, §8) and the pinned backend base `ad0ee98d…`. Do not extend this table with assumptions.

| Milestone | Actual state | What it means for you |
|---|---|---|
| `M1` / `M2` | Existing models, backend and initial integration baseline; historical evidence retained | the science you are consuming exists and is pinned |
| `M3-A` | Architecture audit and engineering plan | design inputs you are reading now |
| `M3-B` | Conditional AI/software integration; supported local model regression restored; runtime exception open | inference works locally; clean-host reproducibility not claimed |
| `M3-C` | Soil, nutrient and crop suitability software | `R1`/`R2` behaviour you see in the mock's shape |
| `M3-D` | Irrigation and pump simulation software | water advice is simulated, not physically executed |
| `M3-E` | Dual-window ventilation and simulation safety | Window A/B independence is a tested property |
| `F01` | Owner-accepted offline structural simulation (Gate A) | firmware reference only; no network authorization |
| `F02-A`…`F02-B3.2-S1` | Durable ingestion design, SQLite foundation, registry/capability primitives, bounded synthetic reference mathematics, bounded soil/`R1`/`R2` compatibility: accepted at their stated scope | partial backend services exist; not the production surface |
| `F02-B3.2-S2` | Reviewer recommends bounded climate/light/`R3` acceptance; owner record pending | treat `R3` as advisory and bounded |
| `F02-B3.2-S3…S5` | Earlier partial work; implementation and acceptance pending | do not assume climate features are final |
| `F02-B4` onward (incl. `F03`) | Not started as authorized checkpoints | durable telemetry ingress, freshness workers and the command ledger are **not** available to you |
| `F04` | Not started — continuous transport simulator and secure gateway integration | no secured device transport exists; no real-time actuation path exists |
| `F05` | Not started — IoT integration gate | no IoT acceptance, no physical authorization |
| `M3-G` `G01`–`G06` | Scoped backend services, **planned** | `G01` auth/tenancy, `G02` scheduler and history, `G03` camera and async inference, `G04` alerts and notifications, `G05` component rollout, `G06` end-to-end staging are proposed contracts, mock-only |
| `M4-C` physical integration | After hardware and team builds | nothing physical is authorized |
| `M5` release | Gate SW and Gate FULL both open | no release, no deployment claim |

Two consequences you must internalize: **(1)** the six journeys and the 40 screens are design-complete and mock-executable, but several of their data sources are proposed contracts that no backend serves yet; **(2)** nothing in `M4-C`/`M5` exists, so any statement that “the app controls the pump” is false for this package.

### A.6 Evidence classes

Every field you render carries one of six classes. The class decides what you may claim in UI text, tests and your own handover document.

| Class | Meaning | Example |
|---|---|---|
| `CURRENT_OBSERVED` | captured from the running backend in this project, sanitized | `GET /api/v1/health` 200 body |
| `CURRENT_SOURCE_DERIVED` | read from the pinned source, not captured at runtime | request bodies of `POST /api/v1/workflow/evaluate` |
| `SIMULATION_ONLY` | a bounded simulation surface, not physical | `/api/v1/pump-simulation/*` |
| `PROPOSED_MOCK_ONLY` | a proposed `G01`–`G06` contract, exercised only against the local mock | `G02-PUMP-INTENT-V1` |
| `UNRESOLVED_FAIL_CLOSED` | no proven source; must render unavailable | `SCR-C03 factor_checks[]` |
| `FUTURE_PRODUCTION_APPROVAL` | requires an approval that does not exist | any live exposure of the 57 current routes |

### A.7 Crop catalogue versus model coverage

These are two different things and the UI must not merge them.

- **Catalogue (`GET /api/v1/profiles/crops`):** `20` crop profiles, `18` enabled, `2` archived (`wheat`, `maize`), `9` marked greenhouse-compatible. Catalogue presence means “this crop is described”, nothing more.
- **Climate models:** trained pipelines exist for **tomato** and **cucumber** only. Tomato deploys a GRU humidity model and a **persistence fallback** for temperature (the CatBoost temperature model remains diagnostic); cucumber uses a `122`-feature LightGBM/XGBoost/ExtraTrees pipeline. Climate inference needs `6` chronological samples at `5`-minute cadence over `10` ordered features and predicts a `10`-minute horizon.
- **Disease models:** `tomato v1` (EfficientNet-B0, `10` classes, confidence in probability, `validation_blocked_development_only`) and `cucumber v1` (EfficientNet-B0 + YOLO11n ROI fusion, `6` classes, confidence in percent, `development_only_external_validation_pending`).
- **Everything else fails closed.** No cross-crop fallback, no "nearest model" substitution, no client-side inference.

A greenhouse badge on a crop is a catalogue attribute. A climatic prediction is a model capability for two crops. Your screen must show both facts separately (`SCR-B05`, `SCR-D05`).

### A.8 Scientific limits you must render honestly

- A single `BME280` measures indoor conditions; it cannot report outdoor weather simultaneously. Pressure is not a climate feature.
- `BH1750` reports **lux**. It is never converted to `PPFD` or `Iglob` without an approved calibration contract.
- `YF-S401` flow pulses are **uncalibrated**; raw pulses stay raw pulses and never become litres on screen.
- Two float switches give discrete low/high states; they never become a tank percentage.
- `MQ135` is an uncalibrated gas proxy; it is never displayed as measured CO₂ ppm.
- Disease output is guidance with a confidence and a limitation, never a diagnosis, never a pesticide dose.
- An unknown or missing measurement is `null` + a reason, rendered as “not available”. It is **never** `0`, never an empty success, never a green badge.

### A.9 Who owns what

| Concern | Backend (authoritative) | Flutter (yours) |
|---|---|---|
| Rules `R1`–`R5`, thresholds, rankings, dose recommendations | computes and returns | renders verbatim, with the returned caveats |
| Inference (climate, disease) | computes, returns version/confidence/limitations | uploads valid input, renders the result and its limits |
| Authorization, roles, tenancy | will enforce once `G01` exists | presents session state; never treats `farm`/`plot` strings as security |
| Physical state truth | owns lifecycle and confirmation | shows stages honestly; never promotes `dispatched` to `confirmed` |
| Time and units | UTC ISO-8601 instants, native units | formats for display in farm timezone; keeps wire units |
| Offline behaviour | none required | scoped **read-only** cache with `fetchedAtUtc`; **no** offline command queue |
| Persistence of intent | proposed `G02`/`G06` | submits intent, displays the returned lifecycle |

---

## B. Flutter setup from zero

### B.1 What you receive

A package, not a repository of Flutter code. It contains the pinned backend surface, `27` proposed contracts with `128` JSON Schemas and `263` synthetic fixtures, a runnable Python mock, `40` screen contracts, a bilingual design system with verified contrast tokens, six journey definitions, and this guide. You write the application.

### B.2 Toolchain

Record every version you use; the owner will ask for it in the handover (§H).

| Item | Requirement | How to report it |
|---|---|---|
| Flutter channel/version | stable channel; team-selected and pinned | paste `flutter --version` output verbatim |
| Dart SDK | whatever the chosen Flutter ships; pinned in `pubspec.yaml` `environment` | quote `pubspec.yaml` and `pubspec.lock` |
| Platforms | declare the targets you actually build: Android, iOS, web, Windows, macOS, Linux | list them with build evidence |
| Python for the mock | 3.10+; the issuing lane used 3.11 with `jsonschema` 4.25.1 | paste interpreter version |

```bash
flutter --version
flutter doctor -v
```

`flutter doctor -v` output goes into your handover unchanged. If a platform toolchain is missing, say so; a missing iOS toolchain is a fact, not a failure of the app.

### B.3 Project creation

**Clean project**

```bash
flutter create --org com.agrisense --project-name agrisense_flutter \
  --platforms=android,ios,web,windows,macos,linux agrisense_flutter
cd agrisense_flutter
flutter pub get
```

**Existing project**

```bash
cd existing_app
# set environment.sdk to the Flutter-bundled Dart SDK
# add the dependency set in B.5 and commit pubspec.lock
flutter pub get
```

Either way, commit `pubspec.yaml` **and** `pubspec.lock`. A delivery without a lock file is rejected (§H).

### B.4 Source tree

The reference tree is `architecture/FLUTTER_APPLICATION_ARCHITECTURE.md`; this is its shape, and it is the shape your reviewer will expect.

```
lib/
  app/
    bootstrap.dart            # env load, logging, l10n/theme restore, DI scope
    agrisense_app.dart        # MaterialApp.router, independent locale + themeMode
    router/app_router.dart    # typed routes + guards for all 40 screens
  core/
    config/env_config.dart    # compile-time profile, base URI, timeouts
    network/http_client.dart  # timeouts, TLS verification, X-Request-ID, Accept-Language
    network/auth_interceptor.dart
    network/error_normalizer.dart
    network/api_contract_headers.dart
    cache/scoped_read_cache.dart
    cache/cache_freshness.dart
    session/session_state.dart, context_selection_state.dart, preferences_store.dart
    logging/diagnostic_logger.dart, log_redactor.dart
    formatting/unit_formatter.dart, timestamp_formatter.dart, enum_mapper.dart
    theme/app_theme.dart, color_tokens.dart, typography_tokens.dart, spacing_tokens.dart
    accessibility/semantics_helpers.dart
    widgets/  (page header, metric card, freshness badge, chart card, timeline, placeholders, refusal dialog)
  features/
    bootstrap_onboarding/  farm_context/  pre_planting/  cultivation_monitoring/
    irrigation/  ventilation/  camera_disease/  automation_alerts/  reports_settings/
    <feature>/data/dtos/ <feature>/data/repositories/ <feature>/domain/entities/ <feature>/presentation/
  l10n/
    app_en.arb
    app_ar.arb
test/
  core/  design/  safety/  features/
integration_test/
  journey_j1_to_j6_flow_test.dart
  navigation_guards_test.dart
```

Rules that make this tree worth having: screens depend on **domain interfaces**, never on HTTP; DTOs live with their feature; `core/` never imports a feature; every feature is independently testable without a running server.

### B.5 State, routing and transport

Pick one of each and stay with it. The reference architecture allows `Riverpod AsyncNotifier/Notifier`, `Bloc`, or a constructor-injected `ChangeNotifier`, a `go_router`-style declarative router, and one transport abstraction. Mixing two state solutions inside one delivery is a review defect.

**One UI state union, used everywhere**

```dart
// Illustrative Dart (not compiled).
sealed class ScreenState<T> {
  const ScreenState();
}
final class Loading<T> extends ScreenState<T> { const Loading(); }
final class Data<T> extends ScreenState<T> {
  const Data(this.value, {required this.fetchedAtUtc, required this.provenance});
  final T value;
  final DateTime fetchedAtUtc;
  final Provenance provenance;
}
final class Stale<T> extends ScreenState<T> {
  const Stale(this.value, {required this.fetchedAtUtc, required this.reason});
  final T value; final DateTime fetchedAtUtc; final String reason;
}
final class Empty<T> extends ScreenState<T> { const Empty(this.reason); final String reason; }
final class Degraded<T> extends ScreenState<T> { const Degraded(this.reason, {this.partial}); final String reason; final T? partial; }
final class Unsupported<T> extends ScreenState<T> { const Unsupported(this.reason); final String reason; }
final class Unauthorized<T> extends ScreenState<T> { const Unauthorized(this.reason); final String reason; }
final class Offline<T> extends ScreenState<T> { const Offline(this.cachedAtUtc); final DateTime? cachedAtUtc; }
final class Failure<T> extends ScreenState<T> { const Failure(this.error); final AppFailure error; }
```

**One transport abstraction**

```dart
// Illustrative Dart (not compiled).
abstract interface class AgriTransport {
  Future<ApiResponse> send(ApiRequest request);          // typed JSON
  Future<ApiResponse> upload(ApiRequest request, UploadPart part); // multipart, bounded size
}

final class ApiRequest {
  const ApiRequest({required this.method, required this.path, this.query = const {},
    this.body, this.idempotencyKey, this.headers = const {}});
  final String method; final String path; final Map<String, String> query;
  final Object? body; final String? idempotencyKey; final Map<String, String> headers;
}
```

Two implementations of exactly the same interface: `MockContractAdapter` (talks to the local mock) and `LiveHttpContractAdapter` (talks to a future approved host). The screens cannot tell them apart — that is the point, and it is how you switch later without rewriting screen logic (§F.7).

**One failure type**

```dart
// Illustrative Dart (not compiled).
sealed class AppFailure {
  const AppFailure({required this.code, required this.status, this.requestId, this.retryAfterSeconds});
  final String code;          // stable, localizable key: UNAUTHENTICATED, INVALID_INPUT, ...
  final int? status;
  final String? requestId;
  final int? retryAfterSeconds;
  String get messageKey => 'failure.$code';
}
final class NetworkFailure extends AppFailure { const NetworkFailure({required super.code, super.status}); }
final class ContractFailure extends AppFailure { const ContractFailure({required super.code, super.status, super.requestId}); }
final class RefusedFailure extends AppFailure { const RefusedFailure({required super.code, required super.status, super.requestId, super.retryAfterSeconds}); }
final class UnsupportedFailure extends AppFailure { const UnsupportedFailure({required super.code, super.status}); }
```

### B.6 Environment configuration

Two compile-time profiles, one active per build, chosen at build time and never at runtime:

| Profile | Base URI | Use | Constraint |
|---|---|---|---|
| `mockContract` | `http://127.0.0.1:8765` | local development and tests | loopback only; Android emulator needs `10.0.2.2` and a per-platform note; never shipped as a fallback |
| `approvedStaging` | *none assigned* | future | **unavailable**: there is no approved staging host; the profile exists so the code has a shape, not so you can point it somewhere |

```bash
flutter run --dart-define=AGRISENSE_PROFILE=mockContract
flutter run --dart-define=AGRISENSE_PROFILE=mockContract \
            --dart-define=AGRISENSE_BASE_URL=http://127.0.0.1:8765 \
            --dart-define=AGRISENSE_TIMEOUT_MS=10000
```

```dart
// Illustrative Dart (not compiled). Non-secret configuration only.
final class EnvConfig {
  const EnvConfig({required this.profile, required this.baseUrl, required this.timeout});
  final Profile profile; final Uri baseUrl; final Duration timeout;

  static EnvConfig fromDefines() {
    const profile = String.fromEnvironment('AGRISENSE_PROFILE', defaultValue: 'mockContract');
    const baseUrl = String.fromEnvironment('AGRISENSE_BASE_URL');
    const timeoutMs = int.fromEnvironment('AGRISENSE_TIMEOUT_MS', defaultValue: 10000);
    if (profile == 'approvedStaging' && baseUrl.isEmpty) {
      throw StateError('approvedStaging has no assigned host; refusing to start');
    }
    return EnvConfig(
      profile: profile == 'approvedStaging' ? Profile.approvedStaging : Profile.mockContract,
      baseUrl: Uri.parse(baseUrl.isEmpty ? 'http://127.0.0.1:8765' : baseUrl),
      timeout: Duration(milliseconds: timeoutMs),
    );
  }
}
```

**Never** put a secret, a token, an API key or a production host into `--dart-define`, a checked-in `.env`, or the app bundle. There is no secret this application needs: the mock's synthetic bearer token is public and local (`mock-access-token` and its documented variants in `mock/README.md`).

### B.7 Session presentation

Until `G01` exists, sessions are a **presentation** concern, not an authorization claim. Show four states and nothing else:

| State | Trigger | Screen behaviour |
|---|---|---|
| `Unauthenticated` | no token, or 401 `UNAUTHENTICATED` | route to `SCR-A04`; show sign-in entry point |
| `DevAnonymousCandidate` | mock profile with the documented synthetic bearer | show a visible "development session" badge; never claim a real identity |
| `Authenticated` | future `G01-SESSION` contract | show membership, farm and unit scope as returned |
| `Expired` | 401 `SESSION_EXPIRED` | clear the scoped cache, return to `SCR-A04`, keep language and theme |

The mock resolves a bearer token to a synthetic account/role/membership. That is a test fixture, not a security model. Never build a UI that states the user is authorized because a `farm_id` string matched.

### B.8 Running the mock

```bash
cd <package-root>
python3 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r mock/requirements.lock   # or: pip install jsonschema==4.25.1
python mock/server.py --host 127.0.0.1 --port 8765
curl -s http://127.0.0.1:8765/api/v1/health
```

The full protocol (modes, headers, scenario surfaces, reset, journeys, lifecycle stages) is in §F and `mock/README.md`. The mock must bind loopback only; it refuses anything else.

### B.9 Command reference

| Purpose | Command |
|---|---|
| versions | `flutter --version` |
| environment health | `flutter doctor -v` |
| dependencies | `flutter pub get` |
| localization generation | `flutter gen-l10n` |
| formatting gate | `dart format --output=none --set-exit-if-changed .` |
| static analysis gate | `flutter analyze` |
| unit + widget tests | `flutter test` |
| integration tests | `flutter test integration_test` |
| Android debug build | `flutter build apk --debug` |
| Android app bundle | `flutter build appbundle --release` |
| iOS (on macOS) | `flutter build ios --no-codesign` |
| web | `flutter build web` |
| desktop | `flutter build windows` / `macos` / `linux` |

Supported-target builds must be **run by you** and their real output reported. This guide names the commands; it does not claim any of them succeeded.

### B.10 Tests

Minimum test layers, all required at handover:

1. **Unit** — DTO parsing (`null` stays `null`, unknown enum becomes `UnknownBackendEnum(raw)`), error normalization, unit/timestamp formatting, cache key isolation, redaction.
2. **Widget** — every screen state union branch for at least one screen per family; 2×2 locale/theme matrix (`en_light`, `en_dark`, `ar_light`, `ar_dark`).
3. **Safety** — pre-planting has no actuation widget; open-field has no ventilation route; Window A and B render independently; upload receipt ≠ diagnosis.
4. **Integration** — the six journeys against the mock, driven end to end, with the mock started by the test harness.

---

## C. Design system, theming and bilingual UI

Everything here comes from `DESIGN_SYSTEM_AR_EN.md`, `design/design-tokens.json` and `design/localization-contract.json`. The palette is owner-anchored and contrast-verified; do not "improve" it without an approved change.

### C.1 Colour tokens

Light theme (semantic roles, exact values):

| Role | Token | Value |
|---|---|---|
| canvas | `bg_canvas` | `#F5F7F2` |
| primary surface | `surface_primary` | `#FFFFFF` |
| secondary surface | `surface_secondary` | `#EDF2EA` |
| primary action | `action_primary` | `#236345` |
| on primary action | `on_action_primary` | `#FFFFFF` |
| primary container | `action_primary_container` | `#D8EBDD` |
| on primary container | `on_action_primary_container` | `#123826` |
| secondary action | `action_secondary` / text-safe `#42682E` | `#507C39` |
| earth accent | `earth_accent` / text-safe `#7D532D` | `#95683E` |
| text primary | `text_primary` | `#172820` |
| text secondary | `text_secondary` | `#384B41` |
| text muted | `text_muted` | `#475C52` |
| border subtle / strong | `border_subtle` / `border_strong` | `#C6D1CA` / `#6B7E74` |
| focus ring | `focus_ring` | `#195238` |
| success fg/bg | `state_success_*` | `#1F6B43` on `#E4F2EA` |
| warning fg/bg | `state_warning_*` | `#8A5300` on `#FDF0D5` |
| error fg/bg | `state_error_*` | `#B3261E` on `#FBEAEA` |
| info fg/bg | `state_info_*` | `#1D5C87` on `#E3F0F8` |
| stale fg/bg | `state_stale_*` | `#6B532B` on `#F5EFE3` |
| unknown fg/bg | `state_unknown_*` | `#4F5B66` on `#ECEFF2` |
| degraded fg/bg | `state_degraded_*` | `#7C4A03` on `#F9ECDC` |
| unavailable fg/bg | `state_unavailable_*` | `#57615C` on `#E8ECE9` |
| safety refusal fg/bg | `safety_refusal_*` | `#9C1E17` on `#FCE8E6` |
| safety pending fg/bg | `safety_pending_*` | `#1D5C87` on `#E3F0F8` |
| sensor quality | verified `#1F6B43` · uncalibrated `#8A5300` · suspect `#B3261E` · missing `#4F5B66` | as listed |
| chart series | temp `#236345` · humidity `#1D5C87` · soil `#7D532D` · threshold `#B3261E` · selected `#195238` | as listed |

Dark theme: `bg_canvas #101B15`, `surface_primary #1A2820`, `text_primary #E5EFE6`, action `#9DDBAA`, secondary `#C0D99B`, earth `#D3AB78`. The complete dark table is `design/design-tokens.json`.

**Contrast.** `28` calculated WCAG 2.1 pairs are recorded, with `>=4.5:1` for text and `>=3.0:1` for boundaries; two accents have documented text-safe variants (`#42682E`, `#7D532D`) used on tinted containers. Any new pair you introduce must be calculated and recorded, not eyeballed.

### C.2 Type, spacing, shape, elevation

| Axis | Values |
|---|---|
| Latin type | `Noto Sans`; Arabic `Noto Sans Arabic`; tabular figures for sensor values, timestamps, litres, durations, percentages |
| Scale | display 28/1.25/700 · headline 22/1.3/700 · title-lg 18/1.35/600 · title-md 16/1.4/600 · body 16/1.5/400 · caption 12/1.4/400 |
| Spacing | 4 · 8 · 12 · 16 · 24 · 32 (`xs`…`xxl`); page padding 16 compact / 24 expanded; card gap 12 |
| Radius | 8 · 12 · 16 · pill 999 |
| Elevation | flat 0 · card 1 · sticky bar 2 · modal 6 |
| Touch | minimum interactive 48 dp; minimum gap between destructive and primary 12 dp |
| Breakpoints | compact ≤ 599 · medium ≥ 600 · expanded ≥ 1024 dp |

### C.3 Components and states

`17` reusable components are specified. The ones that carry the product's honesty are: `AgriMetricCard` (value + unit + provenance + freshness + quality), `FreshnessQualityBadge`, `SuitabilityBadge`, `OperationTimeline`, `AgriStatusBanner`, `StatePlaceholders` (loading/empty/offline/unauthorized/unsupported), `SafetyConfirmDialog`, `TimeSeriesChartCard` (chart with a data-table toggle), `LocaleThemeSelector`.

Component state matrix — every interactive component must define: default, hover/focus, pressed, disabled, loading, error, and "unavailable" (a real state, not a greyed-out button pretending to be enabled).

### C.4 Charts, tables and banners

- Charts never invent points. A missing sample renders as a gap with a labelled marker, never as zero and never interpolated silently. If you interpolate for visual continuity, say so in the legend.
- Every chart has an accessible table alternative, and both come from the same data.
- Threshold lines are styled by token and labelled with their source (`chart_series_4_threshold`), never inferred by the client.
- Tables use tabular figures, right-align numbers in LTR and mirror correctly in RTL, and never truncate a unit.
- Banners are semantic: refusal, pending, stale, unknown, degraded, offline, unsupported. Each one carries icon + text + colour, because colour alone is forbidden.

### C.5 Arabic RTL and English LTR

- `l10n.yaml` with `app_en.arb` as the template and `app_ar.arb` as the translation; `37` foundational keys already exist and must grow with your screens, never shrink.
- Language and theme are **independent** preferences, persisted separately (`SCR-A02`, `SCR-I03`). `ar + light`, `ar + dark`, `en + light`, `en + dark` are all supported and all tested.
- Use `Directionality` from the locale; do not hardcode `TextDirection.ltr`. Icons with direction (arrows, chevrons, progress) mirror; media controls and logos do not.
- Wire values are **never** translated: enum tokens, contract ids, endpoint ids, ids, units symbols (`mL`, `°C`, `kPa`) stay as the service sent them. Translate only your labels.
- Mixed numeric and unit text: keep the number and unit as one unbreakable run, use `Intl.NumberFormat` per locale, and never reorder the unit into the middle of a sentence fragment.
- Dates and times: parse UTC, display in the **farm timezone** with an explicit label, and keep an "age" indicator for telemetry. Arabic uses Arabic-Indic digits only where the locale asks for it; wire payloads always use ASCII digits.
- Localized states: loading, empty, unknown, stale, offline, refused, unsupported each need an English and an Arabic string — an English string in an Arabic UI is a defect.

### C.6 Accessibility

- Contrast per §C.1; never colour-only status.
- 48 dp minimum targets, 12 dp minimum separation for destructive actions.
- Scalable text to at least 200% without clipped content; test at `textScaleFactor` 1.0 and 2.0.
- Screen-reader semantics: every icon-only control has a label; charts expose a summary and the table alternative; state banners are announced politely, refusals assertively.
- Responsive: compact single column, medium two-pane where useful, expanded max-width content column; no horizontal scrolling for primary content.
- Focus order follows visual order in both directions; keyboard and switch access work on every actionable element.
- Unknown crop health is never presented as healthy: the unknown state uses the unknown token and an explicit label.

---

## D. Screen-by-screen implementation contracts (40 screens)

Every screen below is a contract, not a suggestion. The columns are the ones the team must satisfy in code review:
identity, purpose, journeys, route, entry conditions, role and scope, inputs and validation, data sources, components,
actions, response-to-view mapping, the nine failure/edge states, accessibility and localization, negative acceptance tests,
definition of done and safety invariants. The machine-readable source of every row is `design/screen-contracts.json`;
this section is the readable consolidation, and the two must not diverge — if they do, the JSON wins and this section is corrected.

Nothing here is approved for production exposure: `production_exposure_approved=false` for all 40 screens, `0/40`.

### D.0 Navigation map and journey-to-screen matrix

```
J1  Open field — Pre-planting — Selected crop
    SCR-A01 -> SCR-B01 -> SCR-B02 -> SCR-B05 -> SCR-B06 -> SCR-C01 -> SCR-C03
J2  Open field — Pre-planting — Ranked alternatives
    SCR-A01 -> SCR-B01 -> SCR-B02 -> SCR-B06 -> SCR-C02 -> SCR-C03
J3  Open field — Existing cultivation
    SCR-A01 -> SCR-B01 -> SCR-B02 -> SCR-B04 -> SCR-D01 -> SCR-D03 -> SCR-D04 -> SCR-E01 -> SCR-G01 -> SCR-G02 -> SCR-G03 -> SCR-H02
J4  Greenhouse — Pre-planting — Selected crop
    SCR-A01 -> SCR-B01 -> SCR-B02 -> SCR-B05 -> SCR-B06 -> SCR-C01 -> SCR-C03
J5  Greenhouse — Pre-planting — Ranked alternatives
    SCR-A01 -> SCR-B01 -> SCR-B02 -> SCR-B06 -> SCR-C02 -> SCR-C03
J6  Greenhouse — Existing cultivation
    SCR-A01 -> SCR-B01 -> SCR-B02 -> SCR-B03 -> SCR-B04 -> SCR-D02 -> SCR-D03 -> SCR-D04 -> SCR-D05 -> SCR-E01 -> SCR-E02 -> SCR-E03 -> SCR-E04 -> SCR-F01 -> SCR-F02 -> SCR-F03 -> SCR-F04 -> SCR-G01 -> SCR-G02 -> SCR-G03 -> SCR-G04 -> SCR-H01 -> SCR-H02 -> SCR-H03 -> SCR-I01
```

| Journey | Backend environment / scenario | Ordered screens |
|---|---|---|
| J1 | `open_field` / `plant_selected_crop` | `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B05` → `SCR-B06` → `SCR-C01` → `SCR-C03` |
| J2 | `open_field` / `recommend_crop` | `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B06` → `SCR-C02` → `SCR-C03` |
| J3 | `open_field` / `monitor_existing_crop` | `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B04` → `SCR-D01` → `SCR-D03` → `SCR-D04` → `SCR-E01` → `SCR-G01` → `SCR-G02` → `SCR-G03` → `SCR-H02` |
| J4 | `greenhouse` / `plant_selected_crop` | `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B05` → `SCR-B06` → `SCR-C01` → `SCR-C03` |
| J5 | `greenhouse` / `recommend_crop` | `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B06` → `SCR-C02` → `SCR-C03` |
| J6 | `greenhouse` / `monitor_existing_crop` | `SCR-A01` → `SCR-B01` → `SCR-B02` → `SCR-B03` → `SCR-B04` → `SCR-D02` → `SCR-D03` → `SCR-D04` → `SCR-D05` → `SCR-E01` → `SCR-E02` → `SCR-E03` → `SCR-E04` → `SCR-F01` → `SCR-F02` → `SCR-F03` → `SCR-F04` → `SCR-G01` → `SCR-G02` → `SCR-G03` → `SCR-G04` → `SCR-H01` → `SCR-H02` → `SCR-H03` → `SCR-I01` |

| Screen | Journeys | Route |
|---|---|---|
| `SCR-A01` | J1, J2, J3, J4, J5, J6 | `/bootstrap/splash` |
| `SCR-A02` | J1, J2, J3, J4, J5, J6 | `/bootstrap/preferences` |
| `SCR-A03` | J1, J2, J3, J4, J5, J6 | `/bootstrap/onboarding` |
| `SCR-A04` | J1, J2, J3, J4, J5, J6 | `/auth/session` |
| `SCR-A05` | J1, J2, J3, J4, J5, J6 | `/auth/membership` |
| `SCR-B01` | J1, J2, J3, J4, J5, J6 | `/context/farms` |
| `SCR-B02` | J1, J2, J3, J4, J5, J6 | `/context/units` |
| `SCR-B03` | J3, J6 | `/context/devices` |
| `SCR-B04` | J1, J2, J3, J4, J5, J6 | `/context/crop-sessions` |
| `SCR-B05` | J1, J2, J4, J5 | `/context/crops` |
| `SCR-B06` | J1, J2, J4, J5 | `/context/site-inputs` |
| `SCR-C01` | J1, J4 | `/pre-planting/selected` |
| `SCR-C02` | J2, J5 | `/pre-planting/ranked` |
| `SCR-C03` | J1, J2, J4, J5 | `/pre-planting/details` |
| `SCR-D01` | J3 | `/monitoring/open-field` |
| `SCR-D02` | J6 | `/monitoring/greenhouse` |
| `SCR-D03` | J3, J6 | `/monitoring/sensors/:sensorId` |
| `SCR-D04` | J3, J6 | `/monitoring/history` |
| `SCR-D05` | J6 | `/monitoring/climate-branches` |
| `SCR-E01` | J3, J6 | `/irrigation/overview` |
| `SCR-E02` | J3, J6 | `/irrigation/pump-lifecycle` |
| `SCR-E03` | J3, J6 | `/irrigation/water-accounting` |
| `SCR-E04` | J6 | `/irrigation/schedule-control` |
| `SCR-F01` | J6 | `/ventilation/overview` |
| `SCR-F02` | J6 | `/ventilation/window-a` |
| `SCR-F03` | J6 | `/ventilation/window-b` |
| `SCR-F04` | J6 | `/ventilation/interlocks` |
| `SCR-G01` | J3, J6 | `/disease/capture` |
| `SCR-G02` | J3, J6 | `/disease/upload-receipt` |
| `SCR-G03` | J3, J6 | `/disease/inference` |
| `SCR-G04` | J3, J6 | `/disease/history` |
| `SCR-H01` | J3, J6 | `/automation/status` |
| `SCR-H02` | J3, J6 | `/alerts/incidents` |
| `SCR-H03` | J3, J6 | `/alerts/preferences` |
| `SCR-I01` | J1, J2, J3, J4, J5, J6 | `/reports` |
| `SCR-I02` | J1, J2, J3, J4, J5, J6 | `/settings` |
| `SCR-I03` | J1, J2, J3, J4, J5, J6 | `/settings/appearance` |
| `SCR-I04` | J1, J2, J3, J4, J5, J6 | `/settings/network-cache` |
| `SCR-I05` | J3, J6 | `/settings/diagnostics` |
| `SCR-I06` | J6 | `/settings/components` |


### Family A — Bootstrap and onboarding

#### SCR-A01 — Splash & Service Availability / شاشة البداية وتوافر الخدمة

- **Purpose.** Check local preferences and probe backend /api/v1/health and /api/v1/integration/status before routing.
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/bootstrap/splash`.
- **Entry conditions.** App cold start or manual environment reset.
- **Role and scope boundary.** Public/dev bootstrap candidate; no G01 token required for /api/v1/health; never triggers silent mock fallback.
- **Inputs and validation.** EnvConfig.baseUrl EnvConfig.contractProfile — Connect timeout <=10s; baseUrl must be HTTPS in non-local staging/approved profiles.
- **Data sources.** current: `ep_v1_health_get`, `ep_v1_integration_status_get`. **Availability class.** `CURRENT_OBSERVED_BOUNDED_RESPONSE`.
- **Required components.** `AgriLoadingSkeleton`, `AgriStatusBanner`, `LocaleThemeSelector`.
- **User actions.** Tap Retry on failed probe; Switch to Offline Read-Only Mode if cached snapshot exists.
- **Response-to-view mapping.**
    - `health.status` → Service readiness badge
    - `health.version` → Footer observed service version (not authorization)
    - `integration.component_registry` → Component diagnostics only; not a feature authorization gate
- **Happy path.** Cold start probes /api/v1/health (200) and /api/v1/integration/status (200), then routes to SCR-A02 (first run) or SCR-A04/SCR-B01.
- **Failure and edge states.**
    - *Loading.* Show brand header + AgriLoadingSkeleton while health check executes.
    - *Empty.* NOT_APPLICABLE: Bootstrap probe either returns health JSON or fails with connection error.
    - *Stale.* NOT_APPLICABLE: Live startup probe is never served from stale cache as fresh readiness.
    - *Unknown.* If status field is unrecognized, display Unknown Service Status warning badge.
    - *Degraded.* Component registry is diagnostic only; require separate approved feature authorization and capability checks before enabling controls.
    - *Unsupported.* If API major version mismatches pinned contract, block live actions with upgrade-required banner.
    - *Offline.* Show Offline Banner; allow browsing scoped read-only cache only if prior snapshot exists.
    - *Unauthorized.* If staging gateway returns 401/403 before health, route to SCR-A04 Sign-In gate.
    - *Error and retry.* Display normalized AppFailure + Request ID + Retry button; never auto-switch to mocks.
- **Accessibility and localization.** EN LTR / AR RTL centered logo + accessible status announcement; works in Light/Dark without color-only cues.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify live /api/v1/health 503 does NOT silently switch to mock fixtures.
    - Verify language/theme load prior to network call.
- **Definition of done.** Splash resolves health/capability state cleanly in 2x2 matrix and enforces explicit retry on network error.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-A02 — First-Run Language & Theme Setup / إعداد اللغة والمظهر لأول مرة

- **Purpose.** Allow farmer to choose English/Arabic and Light/Dark/System independently before entering workflows.
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/bootstrap/preferences`.
- **Entry conditions.** First launch or persisted preferences missing.
- **Role and scope boundary.** Local device preference only; no backend call or auth required.
- **Inputs and validation.** selectedLocale (en|ar) selectedThemeMode (light|dark|system) — Only supported locales (en, ar) and theme modes persisted locally.
- **Data sources.** local state only. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `LocaleThemeSelector`.
- **User actions.** Select English or العربية; Select Light, Dark, or System; Tap Continue.
- **Response-to-view mapping.**
    - `selectedLocale` → App locale & LTR/RTL directionality
    - `selectedThemeMode` → Material ThemeMode
- **Happy path.** User selects Arabic + Dark, previews immediate RTL dark layout, persists settings, and advances to SCR-A03.
- **Failure and edge states.**
    - *Loading.* NOT_APPLICABLE: Local synchronous/SharedPreferences initialization.
    - *Empty.* NOT_APPLICABLE: Two fixed locale choices and three theme choices always present.
    - *Stale.* NOT_APPLICABLE: Local UI preference.
    - *Unknown.* If stored preference string is corrupted, reset cleanly to en + system.
    - *Degraded.* NOT_APPLICABLE: Offline-capable local screen.
    - *Unsupported.* NOT_APPLICABLE: Both EN/AR and Light/Dark are always supported.
    - *Offline.* Fully functional offline.
    - *Unauthorized.* NOT_APPLICABLE: Pre-auth local preference screen.
    - *Error and retry.* If local storage write fails, show inline persistence warning and allow session continuation.
- **Accessibility and localization.** 48dp+ radio cards; immediate Directionality flip on locale tap; WCAG contrast verified in both themes.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify changing language does not overwrite themeMode.
    - Verify changing themeMode does not overwrite language.
- **Definition of done.** 2x2 combinations persist across simulated app restart without altering each other.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-A03 — Product & Safety Onboarding / التعريف بالمنصة وحدود السلامة

- **Purpose.** Communicate six-journey scope, advisory vs actuation boundaries, sensor limitations, and uncommissioned hardware status.
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/bootstrap/onboarding`.
- **Entry conditions.** First run after SCR-A02 or opened from Help.
- **Role and scope boundary.** Local educational gate; no mutation endpoints.
- **Inputs and validation.** acknowledgedSafetyDisclosure (bool) — User acknowledgment boolean persisted locally.
- **Data sources.** local state only. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `AgriStatusBanner`.
- **User actions.** Swipe onboarding pages; Acknowledge advisory/safety limits; Continue to SCR-A04 or SCR-B01.
- **Response-to-view mapping.**
    - `acknowledgedSafetyDisclosure` → Enables Continue CTA
- **Happy path.** Farmer reads J1-J6 capabilities, non-actuation disclosure, and continues.
- **Failure and edge states.**
    - *Loading.* NOT_APPLICABLE: Static localized onboarding content.
    - *Empty.* NOT_APPLICABLE: Bundled localized copy.
    - *Stale.* NOT_APPLICABLE: Static content.
    - *Unknown.* NOT_APPLICABLE: No dynamic telemetry.
    - *Degraded.* NOT_APPLICABLE: Works independently of backend.
    - *Unsupported.* NOT_APPLICABLE: Static educational screen.
    - *Offline.* Fully readable offline.
    - *Unauthorized.* NOT_APPLICABLE: Pre-auth educational step.
    - *Error and retry.* Local persistence warning only if acknowledgment write fails.
- **Accessibility and localization.** Readable step indicators in LTR/RTL; screen-reader traversal of each safety boundary.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify onboarding does not imply physical pump/window actuation is commissioned.
- **Definition of done.** Onboarding renders localized safety boundaries cleanly across EN/AR and Light/Dark.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-A04 — Sign-In, Logout & Session Expiry Gate / تسجيل الدخول وحالة الجلسة

- **Purpose.** Present proposed G01 authentication, token refresh failure, logout, and explicit dev-candidate anonymous banner when G01 is absent.
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/auth/session`.
- **Entry conditions.** Auth required in staging/prod profile or 401/session-expired event.
- **Role and scope boundary.** PROPOSED_MOCK_ONLY until G01 auth is implemented; never embeds static adapter or admin credentials.
- **Inputs and validation.** usernameOrPhone password — Non-empty credentials; password masked; zero token logging.
- **Data sources.** proposed: `G01-AUTH-LOGIN-V1`, `G01-AUTH-LOGOUT-V1`, `G01-AUTH-REFRESH-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `AgriStatusBanner`, `SafetyConfirmDialog`.
- **User actions.** Submit sign-in (disabled in live candidate mode until G01 exists); Sign out (clears scoped cache).
- **Response-to-view mapping.**
    - `session.status` → Signed-in / Expired / Dev-No-Auth banner
    - `session.expires_at_utc` → Farm-tz expiry hint
- **Happy path.** In the mock contract profile, submits G01-AUTH-LOGIN-V1 and routes to SCR-A05; in live candidate mode without G01, disables login with clear unavailable notice.
- **Failure and edge states.**
    - *Loading.* Disable submit button and show inline spinner during auth request.
    - *Empty.* NOT_APPLICABLE: Credential inputs always rendered.
    - *Stale.* NOT_APPLICABLE: Session state is evaluated live.
    - *Unknown.* If session status is ambiguous after refresh, treat as unauthenticated and require re-auth.
    - *Degraded.* If refresh endpoint fails 5xx, warn user without dropping unsaved read-only draft.
    - *Unsupported.* In live Wave 1 backend without G01, explicitly state public auth is not yet available.
    - *Offline.* Disable sign-in CTA with Offline Banner.
    - *Unauthorized.* HTTP 401/403 displays localized invalid-credentials or session-expired message.
    - *Error and retry.* Normalized error banner with Retry; clears sensitive field on 401.
- **Accessibility and localization.** Autofill hints, password visibility toggle >=48dp, localized error announcements.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify logout clears ScopedReadCache completely.
    - Verify live mode never uses X-Agrisence-Trusted-Adapter-Token.
- **Definition of done.** Sign-in/expiry state machine implemented and disabled cleanly when G01 live contract is absent.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-A05 — Proposed Membership & Role Selection / اختيار العضوية والدور الوظيفي

- **Purpose.** Display user farm memberships and RBAC role scopes (Farmer, Agronomist, Technician) once G01 is active.
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/auth/membership`.
- **Entry conditions.** Authenticated G01 session with >=1 membership.
- **Role and scope boundary.** PROPOSED_MOCK_ONLY; farm/plot query params in current backend are scope partitions only, not RBAC.
- **Inputs and validation.** selectedMembershipId selectedRole — Single active membership selection.
- **Data sources.** proposed: `G01-MEMBERSHIPS-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `FarmUnitCard`, `AgriStatusBanner`.
- **User actions.** Select membership; Switch role if multi-role; Continue to SCR-B01.
- **Response-to-view mapping.**
    - `memberships[].farm_name` → Card title
    - `memberships[].role` → Localized role chip (wire enum preserved)
- **Happy path.** User picks farm membership and transitions to SCR-B01 with active tenant/role scope.
- **Failure and edge states.**
    - *Loading.* AgriLoadingSkeleton cards.
    - *Empty.* Show 'No farm memberships assigned' empty state with support instructions.
    - *Stale.* Show cache age pill if displaying last membership list.
    - *Unknown.* Unknown backend role maps to read-only restricted display.
    - *Degraded.* Warn if role permissions list partially loaded; default least privilege.
    - *Unsupported.* Disabled/unavailable badge in Wave 1 live candidate profile until G01.
    - *Offline.* Read-only cached memberships only if already signed in.
    - *Unauthorized.* 401 redirects to SCR-A04.
    - *Error and retry.* Error banner + Retry button.
- **Accessibility and localization.** Role badges use icon + text + contrast; RTL trailing chevron flips cleanly.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify unknown role never elevates privileges to admin/engineering actions.
- **Definition of done.** Role selection enforces least-privilege defaults and clears downstream unit cache on switch.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.


### Family B — Farm, unit and crop context

#### SCR-B01 — Farm Selection / اختيار المزرعة

- **Purpose.** Select active farm scope partition (farm ID + farm timezone) before plot/greenhouse selection.
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/context/farms`.
- **Entry conditions.** Bootstrap complete (and G01 membership active when enabled).
- **Role and scope boundary.** Proposed G01 farm directory; current backend accepts optional farm string partition without tenant auth.
- **Inputs and validation.** selectedFarmId — Non-empty trimmed farm_id string matching backend scope rules.
- **Data sources.** current: `ep_v1_integration_status_get`; proposed: `G01-FARMS-LIST-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `FarmUnitCard`, `AgriStatusBanner`.
- **User actions.** Select farm; Search/filter farms; Refresh list.
- **Response-to-view mapping.**
    - `farms[].farm_id` → Scope identifier
    - `farms[].timezone` → Local display timezone
- **Happy path.** User selects a farm, updating ContextSelectionState and routing to SCR-B02.
- **Failure and edge states.**
    - *Loading.* Skeleton list of farm cards.
    - *Empty.* Empty state explaining no farms configured.
    - *Stale.* Stale pill with timestamp if loaded from scoped read cache.
    - *Unknown.* If farm timezone is missing, label timestamps as UTC explicitly.
    - *Degraded.* Show warning if unit counts failed to load alongside farm list.
    - *Unsupported.* If G01 farm listing unavailable in dev candidate mode, allow explicit dev scope selection banner clearly marked non-auth.
    - *Offline.* Allow selecting cached read-only farm snapshot; disable live refresh.
    - *Unauthorized.* 401/403 routes to SCR-A04 or shows access denied.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** 48dp+ list cards; clear timezone disclosure in EN/AR.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify farm selection clears previous farm's sensor/workflow cache.
- **Definition of done.** Farm selection isolates downstream scope keys and timezone display.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-B02 — Plot or Greenhouse Selection / اختيار القطعة الحقلية أو الصوبة

- **Purpose.** Select an open_field plot or greenhouse unit, locking downstream environment guards (J1-J3 vs J4-J6).
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/context/units`.
- **Entry conditions.** Farm selected on SCR-B01.
- **Role and scope boundary.** Proposed G01 unit list; sets immutable backend environment enum (open_field | greenhouse).
- **Inputs and validation.** selectedUnitId environment (open_field|greenhouse) — Unit environment must be strictly open_field or greenhouse.
- **Data sources.** current: `ep_v1_workflow_plan_get`; proposed: `G01-UNITS-LIST-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `FarmUnitCard`, `AgriStatusBanner`.
- **User actions.** Filter Open Field / Greenhouse; Select unit; Choose Pre-Planting vs Existing Cultivation.
- **Response-to-view mapping.**
    - `units[].plot_id` → Unit scope ID
    - `units[].environment` → Open Field vs Greenhouse badge
- **Happy path.** Selecting an open_field plot routes to J1/J2/J3 and blocks ventilation; selecting a greenhouse routes to J4/J5/J6.
- **Failure and edge states.**
    - *Loading.* Skeleton cards.
    - *Empty.* No plots or greenhouses registered under this farm.
    - *Stale.* Stale badge with last sync age.
    - *Unknown.* Unknown environment enum blocks navigation into monitoring/ventilation with explicit warning.
    - *Degraded.* Show partial device count warning if telemetry metadata omitted.
    - *Unsupported.* NOT_APPLICABLE once unit environment is open_field or greenhouse.
    - *Offline.* Read-only cached unit list.
    - *Unauthorized.* 403 membership mismatch banner.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Distinct icons for Open Field vs Greenhouse + localized text label.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify selecting open_field unit disables and blocks /ventilation/* routes.
- **Definition of done.** Environment selection drives strict route guards across J1-J6.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-B03 — Device & Sensor Presentation / عرض الأجهزة والمستشعرات

- **Purpose.** Show registered sensors, mapping, IoT commissioning mode (disabled vs simulated), and owner hardware limitations.
- **Journeys.** J3, J6. **Proposed route.** `/context/devices`.
- **Entry conditions.** Farm and unit selected.
- **Role and scope boundary.** Read-only candidate GETs (/api/v1/iot/status, /api/v1/sensors/registry, /api/v1/sensors/mapping); engineering routes excluded from mutation.
- **Inputs and validation.** Read-only view.
- **Data sources.** current: `ep_v1_iot_status_get`, `ep_v1_sensors_registry_get`, `ep_v1_sensors_mapping_get`; proposed: `G01-DEVICES-LIST-V1`. **Availability class.** `CURRENT_OBSERVED_BOUNDED_RESPONSE`.
- **Required components.** `AgriPageHeader`, `SensorMetricCard`, `FreshnessQualityBadge`, `AgriStatusBanner`.
- **User actions.** Inspect sensor specs; Refresh IoT status; Open sensor detail SCR-D03.
- **Response-to-view mapping.**
    - `iot_status.mode` → Commissioning badge (disabled=Not Commissioned)
    - `sensors_registry` → Sensor list + role
    - `sensors_mapping` → Unit-to-sensor binding
- **Happy path.** Displays BME280, BH1750, YF-S401, float switches, MQ135, SG90 servos, ESP32-CAM with explicit hardware/calibration limitations.
- **Failure and edge states.**
    - *Loading.* Skeleton list.
    - *Empty.* No sensors mapped to selected unit.
    - *Stale.* Stale timestamp badge.
    - *Unknown.* Unmapped sensor type marked Unknown Hardware Role.
    - *Degraded.* If iot/status shows mode=disabled or actuation_enabled=false, display clear Hardware Not Commissioned banner.
    - *Unsupported.* Mark uncalibrated sensors (flow pulse, MQ135, lux) as non-convertible.
    - *Offline.* Read-only cached registry snapshot.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Every limitation pill pairs icon + localized warning text.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify mode=disabled never renders an 'Actuation Ready' indicator.
- **Definition of done.** Device presentation truthfully displays commissioning mode and calibration caveats.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-B04 — Crop-Session Selection / اختيار موسم أو جلسة الزراعة

- **Purpose.** Select existing active cultivation session (J3/J6) or start a new pre-planting evaluation session (J1/J2/J4/J5).
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/context/crop-sessions`.
- **Entry conditions.** Unit selected on SCR-B02.
- **Role and scope boundary.** Proposed G01 session persistence; current workflow uses stateless request + farm/plot scope.
- **Inputs and validation.** selectedSessionId OR newPrePlantingIntent — Session stage and crop enum preserved untranslated.
- **Data sources.** current: `ep_v1_profiles_crops_get`, `ep_v1_workflow_plan_get`; proposed: `G01-SESSIONS-LIST-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `CropSessionCard`, `AgriStatusBanner`.
- **User actions.** Open existing monitoring session (J3/J6); Start pre-planting evaluation (J1/J2/J4/J5).
- **Response-to-view mapping.**
    - `sessions[].crop` → Localized crop name
    - `sessions[].stage` → Growth stage badge
    - `sessions[].journey` → J1-J6 label
- **Happy path.** Selecting an existing greenhouse session opens SCR-D02 (J6); starting pre-planting opens SCR-B05/SCR-B06.
- **Failure and edge states.**
    - *Loading.* Skeleton cards.
    - *Empty.* No active cultivation sessions; offer Pre-Planting CTA.
    - *Stale.* Stale session list badge.
    - *Unknown.* Unknown stage renders raw stage code safely with warning.
    - *Degraded.* Warn if climate buffer status unavailable.
    - *Unsupported.* Disable monitoring action for disabled crops (wheat, maize).
    - *Offline.* Cached read-only session list.
    - *Unauthorized.* 401/403 routed cleanly.
    - *Error and retry.* Error + Retry.
- **Accessibility and localization.** 48dp+ cards; clear J1-J6 intent distinction.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify selecting a pre-planting session never navigates to pump/ventilation controls.
- **Definition of done.** Session routing enforces pre-planting vs existing-cultivation separation.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-B05 — Crop Catalog & Eligibility Browser / دليل المحاصيل وأهلية النماذج

- **Purpose.** Browse the 20 crop profiles (18 enabled, 2 archived: wheat/maize; 9 greenhouse-compatible) while keeping catalog eligibility strictly separate from trained-model pipeline availability.
- **Journeys.** J1, J2, J4, J5. **Proposed route.** `/context/crops`.
- **Entry conditions.** Farm/unit context or standalone catalog browsing.
- **Role and scope boundary.** Current observed read-only GET /api/v1/profiles/crops + candidate GET /api/v1/models/registry.
- **Inputs and validation.** searchQuery filterEnvironment (all|open_field|greenhouse) — Read-only filter; disabled crops cannot be chosen for active recommendation.
- **Data sources.** current: `ep_v1_profiles_crops_get`, `ep_v1_profiles_crops_by_id_get`, `ep_v1_models_registry_get`, `ep_v1_models_crops_get`. **Availability class.** `CURRENT_OBSERVED_BOUNDED_RESPONSE`.
- **Required components.** `AgriPageHeader`, `FarmUnitCard`, `SuitabilityIndicatorCard`, `AgriStatusBanner`.
- **User actions.** Search crops; View crop profile details; Select enabled crop for J1/J4.
- **Response-to-view mapping.**
    - `crops[].crop_id` → Key
    - `crops[].enabled` → Active vs Archived pill
    - `crops[].greenhouse_supported` → Environment pill
    - `models_registry` → Separate Climate/Disease ML badge (tomato/cucumber only)
- **Happy path.** User views 20 profiles, sees wheat/maize archived, sees 9 greenhouse-enabled profiles, and sees explicit badge showing ML climate/disease pipelines exist ONLY for tomato and cucumber.
- **Failure and edge states.**
    - *Loading.* Skeleton crop list.
    - *Empty.* No crops match filter.
    - *Stale.* Stale timestamp if cached.
    - *Unknown.* Missing model_registry status displays 'Model Pipeline Status Unknown' rather than assuming support.
    - *Degraded.* If /models/registry fails while /profiles/crops succeeds, show catalog with explicit 'ML Pipeline Availability Unavailable' warning.
    - *Unsupported.* Archived crops (wheat, maize) and non-ML crops disable ML-only badges cleanly.
    - *Offline.* Read-only cached catalog snapshot.
    - *Unauthorized.* NOT_APPLICABLE for current dev read-only endpoints; handles 401/403 if gateway-protected.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Two distinct badges on every card: 'Catalog Eligibility' and 'Trained ML Support' — never merged.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify greenhouse-compatible catalog crop without ML pipeline does NOT display 'Climate AI Ready'.
- **Definition of done.** Catalog vs trained-model distinction verified across all 20 profiles.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-B06 — Soil, Site & Supported Weather Input Form / نموذج بيانات التربة والموقع والطقس

- **Purpose.** Collect validated soil, growing medium, measurement method, optional weather/coordinates, and planting date/intent inputs for PrePlantingRequest / WorkflowRequest.
- **Journeys.** J1, J2, J4, J5. **Proposed route.** `/context/site-inputs`.
- **Entry conditions.** Unit selected (open_field or greenhouse); optional crop chosen (J1/J4) or cleared (J2/J5).
- **Role and scope boundary.** Submits to candidate POST /api/v1/pre-planting/evaluate or /api/v1/workflow/evaluate; no client-side rule computation.
- **Inputs and validation.** soil_ph nitrogen_mg_kg phosphorus_mg_kg potassium_mg_kg soil_moisture_pct soil_type/growing_medium weather_source weather_latitude/longitude planting_date planting_intent — Finite numbers; soil pH 0-14; moisture 0-100%; ISO YYYY-MM-DD planting_date; month 1-12; missing fields omitted (never defaulted to 0).
- **Data sources.** current: `ep_v1_providers_get`, `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `AgriStatusBanner`.
- **User actions.** Enter soil measurements; Optionally pick weather provider; Submit to backend evaluation.
- **Response-to-view mapping.**
    - `providers` → Explicit selectable weather_source options
    - `422 detail[]` → Inline field validation errors
- **Happy path.** Validated inputs submit to backend and navigate to SCR-C01 (J1/J4) or SCR-C02 (J2/J5).
- **Failure and edge states.**
    - *Loading.* Disable submit + show evaluating indicator.
    - *Empty.* Empty optional fields remain null/omitted in JSON.
    - *Stale.* Warn if pre-filled weather data is stale.
    - *Unknown.* Unknown weather provider is not silently substituted.
    - *Degraded.* If /api/v1/providers unavailable, allow manual weather entry with unverified-manual disclosure.
    - *Unsupported.* Hide greenhouse_observations/greenhouse_capability fields when environment == open_field.
    - *Offline.* Disable submit CTA with Offline Banner (no offline rule fallback).
    - *Unauthorized.* 401/403 prompts SCR-A04.
    - *Error and retry.* Map HTTP 422 Pydantic loc[] errors to exact localized form fields.
- **Accessibility and localization.** Labeled inputs with explicit units in EN/AR; error summary announced to screen readers.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify blank numeric field sends null/omitted instead of 0.
    - Verify greenhouse_capability is never sent on open_field.
- **Definition of done.** Form enforces strict PrePlantingRequest/WorkflowRequest schema rules and maps 422 errors accurately.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.


### Family C — Pre-planting

#### SCR-C01 — Selected-Crop Suitability Assessment (J1 & J4) / تقييم ملاءمة المحصول المختار

- **Purpose.** Render backend Rule 1 + weather/greenhouse context + Rule 2 suitability output for a selected crop without actuation.
- **Journeys.** J1, J4. **Proposed route.** `/pre-planting/selected`.
- **Entry conditions.** environment in {open_field, greenhouse}, scenario=plant_selected_crop, crop != null.
- **Role and scope boundary.** Candidate POST endpoints; advisory only; NEVER exposes pump or window actuation.
- **Inputs and validation.** Backend response rendered verbatim; missing values shown as '--'.
- **Data sources.** current: `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post`; proposed: `G06-PREPLANT-PERSIST-V1`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `SuitabilityIndicatorCard`, `AgriStatusBanner`.
- **User actions.** Inspect suitability breakdown; Open SCR-C03 Details; Adjust inputs on SCR-B06.
- **Response-to-view mapping.**
    - `suitability` → Verdict badge
    - `limiting_factors` → Reason list
    - `safety` → Pre-plant non-actuation note
- **Happy path.** Displays backend suitability verdict, seasonal warnings, and explicit Advisory-Only banner.
- **Failure and edge states.**
    - *Loading.* AgriLoadingSkeleton cards.
    - *Empty.* If backend returns no limiting factors, show 'No limiting factors reported' without inventing details.
    - *Stale.* Show evaluation timestamp + inputs snapshot age.
    - *Unknown.* Unknown verdict string renders raw backend status with warning.
    - *Degraded.* Show partial context notice if weather resolution failed during evaluation.
    - *Unsupported.* Unsupported/archived crop renders backend rejection clearly without fallback crop.
    - *Offline.* Cached prior evaluation read-only; re-evaluate disabled.
    - *Unauthorized.* 401/403 handled via SCR-A04.
    - *Error and retry.* 422/500 error banner + Retry.
- **Accessibility and localization.** Non-color-only verdict icons + RTL/LTR layout; zero actuation buttons in DOM.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify zero pump/ventilation action buttons exist on J1 and J4.
- **Definition of done.** J1/J4 selected-crop output renders truthfully with zero actuation affordances.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-C02 — Ranked Crop Alternatives (J2 & J5) / المقارنة والبدائل المرتبة للمحاصيل

- **Purpose.** Render backend-ranked crop recommendations when no crop was pre-selected (scenario=recommend_crop).
- **Journeys.** J2, J5. **Proposed route.** `/pre-planting/ranked`.
- **Entry conditions.** scenario=recommend_crop, crop=null.
- **Role and scope boundary.** Candidate POST endpoints; backend owns ranking; zero client-side sorting/filtering overrides.
- **Inputs and validation.** Preserve server rank order verbatim.
- **Data sources.** current: `ep_v1_pre_planting_evaluate_post`, `ep_v1_workflow_evaluate_post`; proposed: `G06-PREPLANT-PERSIST-V1`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `SuitabilityIndicatorCard`, `AgriStatusBanner`.
- **User actions.** Tap ranked crop to open SCR-C03; Re-run with edited inputs.
- **Response-to-view mapping.**
    - `recommendations[]` → Ordered rank list
    - `recommendations[].crop` → Localized crop name
    - `recommendations[].score` → Backend score
- **Happy path.** Displays ranked crops in backend order with separate ML-pipeline availability chips.
- **Failure and edge states.**
    - *Loading.* Skeleton list.
    - *Empty.* Empty ranking state ('No suitable crops matched constraints') with edit-inputs CTA.
    - *Stale.* Timestamped cached result pill.
    - *Unknown.* Unknown rank field handled safely.
    - *Degraded.* Weather fallback/unavailable notice if weather provider failed.
    - *Unsupported.* Disabled crops never synthetically inserted.
    - *Offline.* Cached ranking snapshot read-only.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Clear rank numbers (1, 2, 3...) + score + model support distinction.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify client never re-sorts or fabricates rankings when backend returns empty list.
- **Definition of done.** Backend ranking order and pre-plant non-actuation invariants verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-C03 — Suitability Details, Reasons & Limitations / تفاصيل الملاءمة والأسباب والقيود العلمية

- **Purpose.** Show detailed soil/climate factor evaluations, season/region trust provenance, and scientific disclaimers for any pre-planting result.
- **Journeys.** J1, J2, J4, J5. **Proposed route.** `/pre-planting/details`.
- **Entry conditions.** Pre-planting evaluation result selected from SCR-C01 or SCR-C02.
- **Role and scope boundary.** Read-only drilldown of backend pre-planting payload.
- **Inputs and validation.** No user inputs.
- **Data sources.** current: `ep_v1_profiles_crops_by_id_get`, `ep_v1_pre_planting_evaluate_post`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `SuitabilityIndicatorCard`, `AgriStatusBanner`.
- **User actions.** Expand factor checks; Compare against crop profile thresholds.
- **Response-to-view mapping.**
    - `factor_checks[]` → Parameter vs optimal range rows
    - `region_trust` → Trusted farm_locations vs caller-declared unverified label
    - `limitations[]` → Scientific limitations
- **Happy path.** Farmer inspects why a crop scored suitable/conditional/unsuitable plus region trust provenance.
- **Failure and edge states.**
    - *Loading.* Skeleton detail sections.
    - *Empty.* Empty factor list message.
    - *Stale.* Displays parent evaluation timestamp.
    - *Unknown.* Unverified caller-declared month/region explicitly labeled 'Unverified Caller Input'.
    - *Degraded.* Missing weather factors labeled '-- (unavailable)'.
    - *Unsupported.* Displays explicit note if crop lacks climate/disease ML pipeline.
    - *Offline.* Works from cached parent evaluation.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Profile detail fetch error banner + Retry.
- **Accessibility and localization.** Structured table accessible to screen readers in LTR/RTL.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify caller-declared region is never labeled as verified farm geography.
- **Definition of done.** Detailed reasons, provenance, and limitations render accurately with zero actuation.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.


### Family D — Cultivation monitoring

#### SCR-D01 — Open-Field Monitoring Dashboard (J3) / لوحة مراقبة الحقل المكشوف

- **Purpose.** Primary dashboard for existing open-field crops showing weather/soil telemetry, optional Rule 4 irrigation summary, optional Rule 5 disease card, and zero greenhouse ventilation UI.
- **Journeys.** J3. **Proposed route.** `/monitoring/open-field`.
- **Entry conditions.** Unit environment == open_field, active crop session.
- **Role and scope boundary.** Candidate workflow/monitoring endpoints; ventilation endpoints strictly forbidden.
- **Inputs and validation.** Display only; missing metrics render '--'.
- **Data sources.** current: `ep_v1_workflow_monitor_post`, `ep_v1_workflow_evaluate_post`, `ep_v1_irrigation_state_get`, `ep_v1_providers_get`; proposed: `G01-SESSIONS-LIST-V1`, `G04-ALERTS-LIST-V1`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `SensorMetricCard`, `FreshnessQualityBadge`, `IrrigationAccountingCard`, `CameraInferenceStatusCard`, `AgriStatusBanner`.
- **User actions.** Refresh monitoring snapshot; Drill into SCR-D03/D04; Open Irrigation SCR-E01; Open Disease SCR-G01.
- **Response-to-view mapping.**
    - `weather` → Weather card + provenance
    - `rule4` → Independent irrigation advisory card
    - `disease` → Independent camera/R5 card
- **Happy path.** Renders open-field weather, soil, irrigation advisory, and crop-health entry cleanly without any greenhouse ventilation UI.
- **Failure and edge states.**
    - *Loading.* Skeleton dashboard grid.
    - *Empty.* No monitoring observations recorded yet.
    - *Stale.* Stale badge on cards exceeding cadence threshold.
    - *Unknown.* Unknown sensor/irrigation state shown explicitly.
    - *Degraded.* If Rule 4 or weather failed, isolate warning to that card while keeping others visible.
    - *Unsupported.* Greenhouse climate forecast & Rule 3 ventilation permanently absent (NOT_APPLICABLE for open_field).
    - *Offline.* Read-only cached dashboard + Offline Banner.
    - *Unauthorized.* 401/403 handled via SCR-A04.
    - *Error and retry.* Normalized error banner + Retry.
- **Accessibility and localization.** Responsive 1/2/3-col grid; no ventilation route or tab reachable.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify Rule 3 / Window A / Window B widgets NEVER mount in J3.
- **Definition of done.** J3 dashboard keeps branches isolated and excludes greenhouse ventilation.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-D02 — Greenhouse Monitoring Dashboard (J6) / لوحة مراقبة الصوبة الزراعية

- **Purpose.** Primary dashboard for existing greenhouse crops presenting indoor sensors, 10-min climate forecast status, and strictly separate Rule 3, Rule 4, and Rule 5 branch cards.
- **Journeys.** J6. **Proposed route.** `/monitoring/greenhouse`.
- **Entry conditions.** Unit environment == greenhouse, active crop session.
- **Role and scope boundary.** Candidate monitoring endpoints; physical actuation blocked until commissioned.
- **Inputs and validation.** Never combine R3/R4/R5 or Window A/B into a single status.
- **Data sources.** current: `ep_v1_workflow_monitor_post`, `ep_v1_workflow_evaluate_post`, `ep_v1_iot_status_get`, `ep_v1_irrigation_state_get`, `ep_v1_models_registry_get`; proposed: `G01-SESSIONS-LIST-V1`, `G04-ALERTS-LIST-V1`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `SensorMetricCard`, `FreshnessQualityBadge`, `VentilationWindowCard`, `IrrigationAccountingCard`, `CameraInferenceStatusCard`, `AgriStatusBanner`.
- **User actions.** Refresh; Open SCR-D05 Climate & Branches; Open SCR-F01 Ventilation; Open SCR-E01 Irrigation; Open SCR-G01 Camera.
- **Response-to-view mapping.**
    - `indoor_sensors` → BME280/BH1750/MQ135 cards
    - `climate_forecast` → 10-min forecast card (tomato/cucumber only)
    - `rule3` → Separate Rule 3 card
    - `rule4` → Separate Rule 4 card
    - `rule5` → Separate Rule 5 card
- **Happy path.** Displays independent indoor metrics, climate pipeline status, and separate R3/R4/R5 cards with Window A and Window B clearly distinct.
- **Failure and edge states.**
    - *Loading.* Skeleton dashboard.
    - *Empty.* No greenhouse readings recorded yet; prompt telemetry cadence.
    - *Stale.* Readings older than 5-min cadence marked Stale.
    - *Unknown.* Unknown Window A/B physical states labeled Unknown.
    - *Degraded.* Failure in one branch (e.g. climate model not loaded) leaves R4/R5 unaffected.
    - *Unsupported.* Non-tomato/cucumber crops mark climate forecast Unsupported (no fallback).
    - *Offline.* Read-only cached snapshot + Offline Banner.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Separate landmark regions for R3, R4, R5, Window A, and Window B.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify failure in Rule 3 does not hide or fail Rule 4 or Rule 5.
- **Definition of done.** J6 dashboard enforces R3/R4/R5 and Window A/B separation across all states.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-D03 — Sensor Detail, Provenance & Freshness / تفاصيل المستشعر والمصدر والحداثة

- **Purpose.** Show detailed metadata, unit, provenance, calibration state, physical hardware caveats (BH1750/BME280/MQ135/YF-S401/float), and latest reading for one sensor.
- **Journeys.** J3, J6. **Proposed route.** `/monitoring/sensors/:sensorId`.
- **Entry conditions.** Sensor selected from SCR-B03 or SCR-D01/D02.
- **Role and scope boundary.** Read-only sensor registry/status inspection.
- **Inputs and validation.** sensorId — Preserve raw values/units; never convert lux->PPFD/Iglob, MQ135->CO2 ppm, or uncalibrated pulses->litres.
- **Data sources.** current: `ep_v1_sensors_registry_get`, `ep_v1_sensors_mapping_get`, `ep_v1_iot_status_get`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `SensorMetricCard`, `FreshnessQualityBadge`, `AgriStatusBanner`.
- **User actions.** Refresh sensor state; Open SCR-D04 history filtered to sensor.
- **Response-to-view mapping.**
    - `sensor.type` → Hardware model
    - `sensor.unit` → Native unit
    - `sensor.calibration_status` → Calibrated vs Uncalibrated badge
    - `sensor.last_reading` → Value + UTC->local time
- **Happy path.** Displays exact sensor capabilities, provenance, freshness age, and scientific limitations.
- **Failure and edge states.**
    - *Loading.* Skeleton detail card.
    - *Empty.* No samples received for this sensor.
    - *Stale.* Stale warning with exact elapsed duration.
    - *Unknown.* Missing calibration or unknown sensor state labeled explicitly.
    - *Degraded.* Noisy/out-of-range flagged Suspect.
    - *Unsupported.* Unsupported derived conversions explicitly disabled with explanation.
    - *Offline.* Read-only cached last reading.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Tabular figures for numbers/timestamps; non-color-only quality badges.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify BH1750 detail never displays PPFD or Iglob conversion.
    - Verify MQ135 never displays true CO2 ppm.
- **Definition of done.** Sensor caveats and raw-unit preservation verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-D04 — Current & Historical Observations / القراءات الحالية والتاريخية

- **Purpose.** Display chronological sensor observations as time-series charts and an accessible tabular view without interpolating missing gaps to zero.
- **Journeys.** J3, J6. **Proposed route.** `/monitoring/history`.
- **Entry conditions.** Active unit selected.
- **Role and scope boundary.** Proposed G02 paginated history contract; current backend holds 6-sample climate buffer without public paginated read GET.
- **Inputs and validation.** timeRange (1h|6h|24h|7d) selectedSeries — UTC wire timestamps rendered in farm timezone; missing intervals remain visual gaps.
- **Data sources.** current: `ep_v1_sensors_mapping_get`; proposed: `G02-TELEMETRY-HISTORY-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `AgriTimeSeriesChart`, `FreshnessQualityBadge`, `AgriStatusBanner`.
- **User actions.** Switch time window; Toggle Chart / Accessible Table; Inspect data point tooltip.
- **Response-to-view mapping.**
    - `series[].timestamp_utc` → X-axis farm local time
    - `series[].value` → Plotted point (null=gap)
    - `series[].quality` → Point quality marker
- **Happy path.** Displays chart with clear missing-data gaps and toggleable data table.
- **Failure and edge states.**
    - *Loading.* Chart skeleton.
    - *Empty.* No historical samples in selected time range.
    - *Stale.* Shows latest sample age banner.
    - *Unknown.* Unknown quality points rendered with distinct hollow marker.
    - *Degraded.* Partial series gap warning.
    - *Unsupported.* Unavailable in live Wave 1 until G02 history GET exists (shows boundary note).
    - *Offline.* Cached read-only recent series.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Full accessible table alternative for screen readers; LTR time progression preserved.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify null observations create chart gaps rather than plotting 0.
- **Definition of done.** Time-series & accessible table preserve missing data and timezone accuracy.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-D05 — Climate Prediction & Branch Separation (R3 / R4 / R5) / تنبؤ المناخ وفصل المسارات (R3 / R4 / R5)

- **Purpose.** Present the 10-min greenhouse climate forecast requirements (6 samples, 5-min cadence, 10 features, tomato/cucumber only, CatBoost diagnostic vs persistence policy) and separate R3/R4/R5 outputs.
- **Journeys.** J6. **Proposed route.** `/monitoring/climate-branches`.
- **Entry conditions.** Unit environment == greenhouse.
- **Role and scope boundary.** Candidate /api/v1/cycle, /api/v1/workflow/evaluate, /api/v1/models/registry; diagnostic CatBoost never labeled as deployed temp forecast.
- **Inputs and validation.** optional run_climate_cycle intent — 6 cadenced samples at 5-min spacing; finite physical bounds; tomato/cucumber only.
- **Data sources.** current: `ep_v1_cycle_post`, `ep_v1_workflow_evaluate_post`, `ep_v1_models_registry_get`, `ep_v1_models_get`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `AgriTimeSeriesChart`, `FreshnessQualityBadge`, `AgriStatusBanner`.
- **User actions.** Inspect 6-sample buffer readiness; Compare R3/R4/R5 independent outcomes.
- **Response-to-view mapping.**
    - `climate.temperature_policy` → persistence_fallback vs GRU
    - `climate.buffer_ready` → x/6 samples badge
    - `branches.rule3` → Ventilation branch card
    - `branches.rule4` → Irrigation branch card
    - `branches.rule5` → Disease advisory branch card
- **Happy path.** Shows 6/6 cadenced readiness, exact model policy (tomato persistence temp / GRU RH; cucumber 122-feature LightGBM/XGBoost/ET), and independent R3/R4/R5 cards.
- **Failure and edge states.**
    - *Loading.* Skeleton branch cards.
    - *Empty.* Buffer at 0/6 samples — explains 30-min cadence requirement.
    - *Stale.* Cadence broken / stale samples invalidate climate inference cleanly.
    - *Unknown.* Unloaded model status shown as Unknown/Not Loaded.
    - *Degraded.* If climate model fails or buffer <6, R4 irrigation & R5 disease remain independently readable.
    - *Unsupported.* Any crop other than tomato or cucumber shows Unsupported Climate Pipeline (no fallback).
    - *Offline.* Cached last forecast read-only.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* 422/500 error banner + Retry.
- **Accessibility and localization.** Three distinct cards for R3, R4, R5 with explicit status icons and localized labels.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify tomato diagnostic CatBoost output is never shown as deployed temperature forecast.
    - Verify unsupported crop never uses tomato/cucumber model.
- **Definition of done.** Climate policy and R3/R4/R5 branch isolation verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.


### Family E — Irrigation

#### SCR-E01 — Water Availability, Safety & Rule 4 Recommendation / توافر المياه والأمان وتوصية الري (Rule 4)

- **Purpose.** Show backend irrigation state, float-switch discrete level (never tank %), safety interlocks, and Rule 4 recommendation separately from actuation.
- **Journeys.** J3, J6. **Proposed route.** `/irrigation/overview`.
- **Entry conditions.** Existing cultivation J3 or J6 (blocked on pre-planting J1/J2/J4/J5).
- **Role and scope boundary.** Candidate GET /api/v1/irrigation/state; recommendation != water delivered.
- **Inputs and validation.** Float switches shown strictly as discrete states (low_ok / low_triggered / contradictory / unknown); never percent.
- **Data sources.** current: `ep_v1_irrigation_state_get`, `ep_v1_workflow_evaluate_post`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `IrrigationAccountingCard`, `FreshnessQualityBadge`, `AgriStatusBanner`.
- **User actions.** Refresh irrigation state; Open SCR-E02 Pump Lifecycle; Open SCR-E03 Accounting.
- **Response-to-view mapping.**
    - `irrigation_state.daily_used_litres` → Used today (if calibrated)
    - `irrigation_state.tank_switches` → Discrete float state
    - `rule4.recommended_dose` → Advisory dose
- **Happy path.** Displays discrete water safety status and backend Rule 4 recommendation clearly separated from physical execution.
- **Failure and edge states.**
    - *Loading.* Skeleton cards.
    - *Empty.* No irrigation recommendations generated yet.
    - *Stale.* Stale tank/state timestamp badge.
    - *Unknown.* Contradictory or missing float switches render Tank Water State Unknown.
    - *Degraded.* Open-field evaluation without simulation opt-in notes advisory/simulation limitation.
    - *Unsupported.* Pre-planting journeys J1/J2/J4/J5 block this screen completely.
    - *Offline.* Read-only cached irrigation state; action buttons disabled.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Non-color-only safety status; explicit units.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify two float switches never render a tank percentage like '50%' or '75%'.
- **Definition of done.** Discrete float representation and advisory-vs-delivery separation verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-E02 — Pump Operation Lifecycle / دورة حياة تشغيل المضخة

- **Purpose.** Display pump operation lifecycle states (requested -> authorized -> dispatched -> acknowledged -> confirmed/unknown) with explicit simulation/uncommissioned disclosure.
- **Journeys.** J3, J6. **Proposed route.** `/irrigation/pump-lifecycle`.
- **Entry conditions.** Existing cultivation J3 or J6.
- **Role and scope boundary.** Simulation lifecycle routes are SIMULATION_ONLY and excluded from normal farmer production execution; hardware is BLOCKED.
- **Inputs and validation.** Preserve exact lifecycle state string; requested/dispatched != confirmed.
- **Data sources.** current: `ep_v1_pump_sim_operations_get`, `ep_v1_pump_sim_operation_by_id_get`, `ep_v1_iot_status_get`. **Availability class.** `SIMULATION_ONLY`.
- **Required components.** `AgriPageHeader`, `OperationLifecycleTimeline`, `AgriStatusBanner`.
- **User actions.** Inspect operation timeline; Filter operations by state.
- **Response-to-view mapping.**
    - `operation.state` → Timeline step
    - `operation.expires_at_utc` → Expiry countdown
    - `iot_status.mode` → Hardware blocked/disabled badge
- **Happy path.** Shows operation timeline distinguishing requested, dispatched, acknowledged, and confirmed vs unknown.
- **Failure and edge states.**
    - *Loading.* Skeleton timeline.
    - *Empty.* No pump operations recorded.
    - *Stale.* Stale operation snapshot badge.
    - *Unknown.* Dispatched without confirmation renders 'Physical Confirmation Unknown'.
    - *Degraded.* Uncommissioned hardware banner always visible while iot_status.mode=disabled.
    - *Unsupported.* Simulation mutation controls disabled in farmer UI.
    - *Offline.* Cached read-only operation history.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Timeline direction mirrors in RTL; step states have icon + label.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify 'dispatched' never renders a green 'Completed' checkmark.
- **Definition of done.** Operation timeline preserves state distinctions and simulation disclosure.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-E03 — Reserved, Delivered & Uncertain Water Accounting / محاسبة المياه المحجوزة والمسلّمة وغير المؤكدة

- **Purpose.** Present water accounting buckets (reserved, confirmed delivered, uncertain/unreconciled) and block litre conversion when YF-S401 is uncalibrated.
- **Journeys.** J3, J6. **Proposed route.** `/irrigation/water-accounting`.
- **Entry conditions.** Existing cultivation J3 or J6.
- **Role and scope boundary.** Simulation accounting GET is SIMULATION_READ_ONLY; confirmed-dose POST is TRUSTED_INTERNAL_ADAPTER_ONLY (never exposed to Flutter).
- **Inputs and validation.** Uncalibrated pulses shown as raw pulse counts only; never converted to litres.
- **Data sources.** current: `ep_v1_pump_sim_accounting_get`, `ep_v1_irrigation_state_get`. **Availability class.** `SIMULATION_ONLY`.
- **Required components.** `AgriPageHeader`, `IrrigationAccountingCard`, `FreshnessQualityBadge`, `AgriStatusBanner`.
- **User actions.** Inspect accounting breakdown; Inspect flow sensor calibration status.
- **Response-to-view mapping.**
    - `accounting.reserved_litres` → Reserved bucket
    - `accounting.delivered_litres` → Confirmed delivered bucket
    - `accounting.uncertain_litres` → Uncertain/unreconciled bucket
- **Happy path.** Displays separate reserved, delivered, and uncertain water rows cleanly.
- **Failure and edge states.**
    - *Loading.* Skeleton accounting rows.
    - *Empty.* Zero recorded water cycles yet.
    - *Stale.* Stale accounting sync warning.
    - *Unknown.* Uncertain volume highlighted when flow sensor unconfirmed.
    - *Degraded.* Uncalibrated YF-S401 hides litre totals and displays raw pulses + calibration warning.
    - *Unsupported.* Trusted internal write (/api/v1/irrigation/confirmed-dose) never exposed in UI.
    - *Offline.* Read-only cached accounting snapshot.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Tabular numbers for all volumes/pulses; clear EN/AR unit labels.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify uncalibrated YF-S401 pulses are never displayed as litres.
- **Definition of done.** Water accounting keeps buckets and calibration state unambiguous.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-E04 — Approved Manual/Scheduled Intent, Stop & Reconciliation / طلب التشغيل اليدوي أو المجدول والإيقاف والمطابقة

- **Purpose.** Present future G02 approved irrigation schedule/manual intent, safe stop request, dose/runtime limits, and reconciliation when commissioned; blocked in Wave 1.
- **Journeys.** J6. **Proposed route.** `/irrigation/schedule-control`.
- **Entry conditions.** Existing greenhouse (or authorized J3) with future G02 + commissioned hardware.
- **Role and scope boundary.** PROPOSED_MOCK_ONLY + BLOCKED while hardware is uncommissioned and G02 is unapproved.
- **Inputs and validation.** requestedDoseOrRuntime commandExpirySeconds — Positive bounded runtime/dose; requires explicit confirmation modal; no offline queuing.
- **Data sources.** current: `ep_v1_iot_status_get`; proposed: `G02-PUMP-INTENT-V1`, `G02-PUMP-STOP-V1`. **Availability class.** `BLOCKED`.
- **Required components.** `AgriPageHeader`, `SafetyConfirmDialog`, `OperationLifecycleTimeline`, `AgriStatusBanner`.
- **User actions.** View blocked/commissioning explanation; (Mock profile only) Submit intent or Stop.
- **Response-to-view mapping.**
    - `iot_status.actuation_enabled` → Hard gate disabling controls when false
    - `intent.expiry` → Command TTL
- **Happy path.** In live Wave 1, displays clear 'Hardware Not Commissioned / Contract Pending G02' disabled state; in the mock profile, demonstrates confirmation -> requested -> dispatched -> reconciliation.
- **Failure and edge states.**
    - *Loading.* Skeleton control card.
    - *Empty.* No scheduled irrigation intents.
    - *Stale.* Block action if telemetry is stale.
    - *Unknown.* Show reconciliation prompt if previous command ended in unknown state.
    - *Degraded.* Disabled when float-switch interlock triggered.
    - *Unsupported.* Disabled in Wave 1 live candidate profile (BLOCKED).
    - *Offline.* Hard disabled offline (never queue actuation offline).
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Refusal reason banner + Retry.
- **Accessibility and localization.** 12dp+ spacing between Stop and Start buttons; >=48dp touch targets.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify controls are disabled offline.
    - Verify controls are disabled when iot_status.actuation_enabled=false.
- **Definition of done.** Safe intent gating, non-queuing offline rule, and blocked Wave 1 disclosure verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.


### Family F — Greenhouse ventilation

#### SCR-F01 — Greenhouse Ventilation Overview & Weather/Dwell Constraints / نظرة عامة على تهوية الصوبة وقيود الطقس والتشغيل

- **Purpose.** Summarize Rule 3 ventilation advisory, weather/rain/wind interlocks, minimum dwell constraints, and independent Window A and Window B summary cards.
- **Journeys.** J6. **Proposed route.** `/ventilation/overview`.
- **Entry conditions.** Unit environment == greenhouse AND existing cultivation J6 (HARD BLOCKED on J1-J5).
- **Role and scope boundary.** Simulation-read candidate /api/v1/vent-simulation/state; hardware BLOCKED; never accessible in open_field.
- **Inputs and validation.** Window A and Window B rendered as two distinct cards; PWM never shown as physical angle.
- **Data sources.** current: `ep_v1_vent_sim_state_get`, `ep_v1_iot_status_get`, `ep_v1_workflow_evaluate_post`. **Availability class.** `SIMULATION_ONLY`.
- **Required components.** `AgriPageHeader`, `VentilationWindowCard`, `FreshnessQualityBadge`, `AgriStatusBanner`.
- **User actions.** Open Window A SCR-F02; Open Window B SCR-F03; Inspect Interlocks SCR-F04.
- **Response-to-view mapping.**
    - `window_a` → Independent Window A card
    - `window_b` → Independent Window B card
    - `dwell_constraint` → Dwell timer
    - `weather_safety` → Rain/wind interlock status
- **Happy path.** Displays Rule 3 summary, weather/dwell constraints, and two separate cards for Window A and Window B.
- **Failure and edge states.**
    - *Loading.* Skeleton two-window layout.
    - *Empty.* No ventilation evaluations recorded yet.
    - *Stale.* Stale vent state badge.
    - *Unknown.* Missing position feedback displays 'Physical Position Unknown'.
    - *Degraded.* Missing outdoor wind/rain sensor triggers weather safety unknown warning.
    - *Unsupported.* HARD BLOCKED on open_field plots (J1-J3) and pre-planting (J4/J5).
    - *Offline.* Read-only cached summary; controls disabled.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Two separate semantic landmarks for Window A and Window B in LTR/RTL.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify open_field plot cannot mount or navigate to SCR-F01.
- **Definition of done.** Window A/B separation and open-field hard block verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-F02 — Window A Independent Control & Lifecycle / التحكم المستقل ودورة حياة النافذة أ

- **Purpose.** Present Window A's independent requested target, confirmed vs unknown physical position, dwell state, and separate lifecycle history.
- **Journeys.** J6. **Proposed route.** `/ventilation/window-a`.
- **Entry conditions.** Greenhouse J6 context.
- **Role and scope boundary.** Simulation lifecycle read/evaluate only in Wave 1; physical SG90 actuator BLOCKED; proposed G02 intent disabled.
- **Inputs and validation.** windowId=window_a (immutable) requestedTargetPct (mock/G02 only) — Requested target != confirmed physical position; PWM duty != physical angle.
- **Data sources.** current: `ep_v1_vent_sim_state_get`, `ep_v1_vent_sim_operation_by_id_get`, `ep_v1_iot_status_get`; proposed: `G02-VENT-INTENT-V1`. **Availability class.** `BLOCKED`.
- **Required components.** `AgriPageHeader`, `VentilationWindowCard`, `OperationLifecycleTimeline`, `SafetyConfirmDialog`, `AgriStatusBanner`.
- **User actions.** Inspect Window A history; View blocked/commissioning gate.
- **Response-to-view mapping.**
    - `window_a.requested_target` → Requested position
    - `window_a.confirmed_position` → Confirmed or Unknown
    - `window_a.history[]` → Window A only timeline
- **Happy path.** Shows Window A state and history completely isolated from Window B.
- **Failure and edge states.**
    - *Loading.* Skeleton Window A card.
    - *Empty.* No Window A operations recorded.
    - *Stale.* Stale Window A state badge.
    - *Unknown.* No position encoder -> 'Physical Position Unknown (Commanded Only)'.
    - *Degraded.* Interlock/dwell active notice.
    - *Unsupported.* Blocked on open_field or pre-planting; blocked in live Wave 1 hardware.
    - *Offline.* Read-only cached Window A state.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Explicit 'Window A / النافذة أ' heading; never shares status with Window B.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify Window A request never mutates Window B displayed state.
- **Definition of done.** Window A isolation and requested-vs-confirmed clarity verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-F03 — Window B Independent Control & Lifecycle / التحكم المستقل ودورة حياة النافذة ب

- **Purpose.** Present Window B's independent requested target, confirmed vs unknown physical position, dwell state, and separate lifecycle history.
- **Journeys.** J6. **Proposed route.** `/ventilation/window-b`.
- **Entry conditions.** Greenhouse J6 context.
- **Role and scope boundary.** Simulation lifecycle read-only in Wave 1; physical SG90 actuator BLOCKED; proposed G02 intent disabled.
- **Inputs and validation.** windowId=window_b (immutable) requestedTargetPct (mock/G02 only) — Requested target != confirmed physical position; PWM duty != physical angle.
- **Data sources.** current: `ep_v1_vent_sim_state_get`, `ep_v1_vent_sim_operation_by_id_get`, `ep_v1_iot_status_get`; proposed: `G02-VENT-INTENT-V1`. **Availability class.** `BLOCKED`.
- **Required components.** `AgriPageHeader`, `VentilationWindowCard`, `OperationLifecycleTimeline`, `SafetyConfirmDialog`, `AgriStatusBanner`.
- **User actions.** Inspect Window B history; View blocked/commissioning gate.
- **Response-to-view mapping.**
    - `window_b.requested_target` → Requested position
    - `window_b.confirmed_position` → Confirmed or Unknown
    - `window_b.history[]` → Window B only timeline
- **Happy path.** Shows Window B state and history completely isolated from Window A.
- **Failure and edge states.**
    - *Loading.* Skeleton Window B card.
    - *Empty.* No Window B operations recorded.
    - *Stale.* Stale Window B state badge.
    - *Unknown.* No position encoder -> 'Physical Position Unknown (Commanded Only)'.
    - *Degraded.* Interlock/dwell active notice.
    - *Unsupported.* Blocked on open_field or pre-planting; blocked in live Wave 1 hardware.
    - *Offline.* Read-only cached Window B state.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Explicit 'Window B / النافذة ب' heading; never shares status with Window A.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify Window B request never alters Window A history.
- **Definition of done.** Window B isolation and requested-vs-confirmed clarity verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-F04 — Interlocks, Refusal Reasons & Requested-vs-Confirmed Audit / الأقفال الوقائية وأسباب الرفض وتدقيق الحالة المؤكدة

- **Purpose.** Detail active weather/safety interlocks, engineering overrides (read-only), refusal codes, and requested vs confirmed/unknown comparison for Window A and Window B.
- **Journeys.** J6. **Proposed route.** `/ventilation/interlocks`.
- **Entry conditions.** Greenhouse J6 context.
- **Role and scope boundary.** Simulation-read GETs (/vent-simulation/overrides, /vent-simulation/state); override mutation routes are SIMULATION_LIFECYCLE_ONLY and hidden from farmer execution.
- **Inputs and validation.** Display exact refusal reasons and override expiry UTC->local.
- **Data sources.** current: `ep_v1_vent_sim_overrides_get`, `ep_v1_vent_sim_override_by_id_get`, `ep_v1_vent_sim_state_get`. **Availability class.** `SIMULATION_ONLY`.
- **Required components.** `AgriPageHeader`, `AlertIncidentCard`, `AgriStatusBanner`.
- **User actions.** Filter Window A vs Window B audit entries; Inspect refusal reason details.
- **Response-to-view mapping.**
    - `interlocks[]` → Active interlock badges
    - `refusal_reasons[]` → Localized refusal explanations
    - `overrides[]` → Active read-only engineering overrides
- **Happy path.** Shows clear side-by-side Requested vs Confirmed/Unknown state table and active interlocks.
- **Failure and edge states.**
    - *Loading.* Skeleton audit table.
    - *Empty.* No active interlocks or refusals recorded.
    - *Stale.* Stale interlock snapshot warning.
    - *Unknown.* Unknown physical feedback explicitly flagged in audit column.
    - *Degraded.* Weather sensor unavailable triggers fail-safe interlock warning.
    - *Unsupported.* Blocked on open_field J1-J3 and pre-planting J4/J5.
    - *Offline.* Read-only cached interlock audit.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Icon + localized text for every refusal; accessible table in EN/AR.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify farmer UI cannot activate or release engineering overrides.
- **Definition of done.** Interlocks, refusal reasons, and requested-vs-confirmed audit verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.


### Family G — Camera and disease

#### SCR-G01 — Camera Capture Request & Pending/Failed Status / طلب التقاط صورة الكاميرا وحالة التنفيذ

- **Purpose.** Initiate or inspect remote camera capture requests (or local image selection) with explicit pending/failed states; ESP32-CAM commissioning is BLOCKED in Wave 1.
- **Journeys.** J3, J6. **Proposed route.** `/disease/capture`.
- **Entry conditions.** Existing cultivation J3 or J6; active crop selected.
- **Role and scope boundary.** Proposed G03 camera capture lifecycle; hardware ESP32-CAM currently BLOCKED (not commissioned).
- **Inputs and validation.** crop_type captureMode (camera_request|gallery_upload) — JPEG/PNG only; camera presence does not imply valid leaf frame.
- **Data sources.** current: `ep_v1_image_guidance_by_crop_get`, `ep_v1_iot_status_get`; proposed: `G03-CAMERA-CAPTURE-V1`, `G03-CAMERA-CAPTURE-STATUS-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `CameraInferenceStatusCard`, `AgriStatusBanner`.
- **User actions.** Review framing guidance; Select local image for upload SCR-G02; (G03/Mock) Request ESP32-CAM capture.
- **Response-to-view mapping.**
    - `guidance` → Crop photography tips
    - `capture.status` → requested | pending | captured | failed | blocked
- **Happy path.** Displays framing guidance and allows selecting a leaf image (or G03 capture request in mock mode) -> moves to SCR-G02.
- **Failure and edge states.**
    - *Loading.* Pending capture progress state.
    - *Empty.* No capture requests submitted yet.
    - *Stale.* Expired capture request marked Stale/Timed Out.
    - *Unknown.* Capture status unknown after timeout.
    - *Degraded.* Low-light / focus warning guidance.
    - *Unsupported.* Remote ESP32-CAM trigger disabled while hardware is BLOCKED (not commissioned).
    - *Offline.* Offline Banner; capture/upload disabled.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Capture failed banner + Retry.
- **Accessibility and localization.** Clear framing guidance in EN/AR; accessible capture/pick buttons >=48dp.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify remote camera trigger stays disabled while iot_status.mode=disabled.
- **Definition of done.** Capture pending/failed/blocked states behave cleanly without simulating photo receipt.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-G02 — Image Upload & Server Receipt Status / رفع الصورة وحالة استلام الخادم

- **Purpose.** Handle multipart leaf image upload and explicitly show 'Uploaded — Server Receipt Only (Not Yet Diagnosed)' before any separate inference runs.
- **Journeys.** J3, J6. **Proposed route.** `/disease/upload-receipt`.
- **Entry conditions.** Leaf image selected/captured in SCR-G01.
- **Role and scope boundary.** Strict separation: upload receipt NEVER presents disease diagnosis.
- **Inputs and validation.** imageFile (JPEG/PNG) crop_type — Validate JPEG/PNG MIME, pixel/file limits before upload; EXIF handled server-side.
- **Data sources.** current: `ep_v1_image_guidance_by_crop_get`; proposed: `G03-IMAGE-UPLOAD-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `CameraInferenceStatusCard`, `AgriStatusBanner`.
- **User actions.** Upload image; Proceed to SCR-G03 Inference.
- **Response-to-view mapping.**
    - `upload.receipt_id` → Receipt ID
    - `upload.received_at_utc` → Receipt timestamp
    - `upload.diagnosis_status` → Fixed: NOT_DIAGNOSED_RECEIPT_ONLY
- **Happy path.** Server confirms image receipt; UI displays explicit 'Receipt Confirmed — Inference Pending/Not Started' badge and button to trigger/view SCR-G03.
- **Failure and edge states.**
    - *Loading.* Upload progress bar (percentage of bytes transferred only).
    - *Empty.* No file selected prompt.
    - *Stale.* Old receipt warns user before re-running inference.
    - *Unknown.* Interrupted upload -> Upload Status Unknown (verify before retry).
    - *Degraded.* Corrupt/oversized file rejected client/server-side with exact message.
    - *Unsupported.* Unsupported file format (e.g., HEIC/SVG) rejected before upload.
    - *Offline.* Upload blocked offline.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Upload failed banner + Retry.
- **Accessibility and localization.** Explicit bilingual warning: upload receipt is NOT a disease diagnosis.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify upload success NEVER renders a disease label or green 'Healthy' diagnosis badge.
- **Definition of done.** Upload receipt strictly separated from Rule 5/model inference across all states.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-G03 — Rule 5 Inference Lifecycle, Results & Limitations / دورة حياة تحليل الأمراض والنتائج والقيود

- **Purpose.** Execute/inspect disease model inference (tomato/cucumber only; development/validation-blocked caveats) and optional Rule 5 bounded advisory guidance.
- **Journeys.** J3, J6. **Proposed route.** `/disease/inference`.
- **Entry conditions.** Valid uploaded image + supported crop (tomato or cucumber).
- **Role and scope boundary.** Candidate POST /api/v1/disease/predict & /api/v1/rules/5/evaluate + proposed G03 async job; development-only models (tomato validation-blocked, cucumber external validation pending).
- **Inputs and validation.** crop_type optional disease_model_version — Only tomato (probability confidence) or cucumber (percent confidence); never run Rule 5 on missing/corrupt image.
- **Data sources.** current: `ep_v1_disease_predict_post`, `ep_v1_rules_5_evaluate_post`, `ep_v1_models_registry_get`, `ep_v1_guidance_coverage_get`; proposed: `G03-DISEASE-JOB-V1`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `CameraInferenceStatusCard`, `OperationLifecycleTimeline`, `AgriStatusBanner`.
- **User actions.** Run/poll inference; Inspect model caveats & Rule 5 advisory; View SCR-G04 History.
- **Response-to-view mapping.**
    - `prediction.label` → Localized class + raw enum
    - `prediction.confidence` → Exact unit (percent vs probability)
    - `prediction.model_status` → Development/validation caveat banner
    - `rule5.advisory` → Optional bounded guidance (never prescription)
- **Happy path.** Displays model version, confidence with exact unit, validation status banner, and separate bounded Rule 5 advisory.
- **Failure and edge states.**
    - *Loading.* Inference queued/running timeline.
    - *Empty.* No inference run for current receipt yet.
    - *Stale.* Older inference marked with capture/model version timestamp.
    - *Unknown.* Abstained / inconclusive output renders 'Inconclusive — Specialist Review Recommended'.
    - *Degraded.* Tomato v1 carries mandatory 'Validation Blocked — Development Only' banner; Cucumber carries 'External Validation Pending'.
    - *Unsupported.* Crops other than tomato/cucumber show Unsupported Disease Model (Rule 5 never runs as fallback).
    - *Offline.* Cached prior inference read-only; new inference disabled.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* 422/500 error banner + Retry.
- **Accessibility and localization.** Distinct icon + text for Abstained, Unsupported, and Development-Only caveats.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify unsupported crop does NOT fall back to Rule 5 generic advice.
    - Verify upload receipt never skips to inferred result.
- **Definition of done.** Inference lifecycle, confidence unit distinction, and Rule 5 disclaimers verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-G04 — Access-Controlled Disease & Image History / سجل صور وفحوصات الأمراض المحمي بصلاحيات

- **Purpose.** Show unit-scoped historical leaf uploads and inference records under G01 access control.
- **Journeys.** J3, J6. **Proposed route.** `/disease/history`.
- **Entry conditions.** Authenticated G01 session with permission to view unit images.
- **Role and scope boundary.** PROPOSED_MOCK_ONLY (G01/G03 required); no unauthenticated image history exposure.
- **Inputs and validation.** filterStatus (all|receipt_only|advisory|abstained) — Thumbnails fetched only with valid authorized session; never logged.
- **Data sources.** proposed: `G01-IMAGE-HISTORY-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `CameraInferenceStatusCard`, `AgriStatusBanner`.
- **User actions.** Filter history; Open item detail SCR-G03.
- **Response-to-view mapping.**
    - `items[].captured_at_utc` → Farm-tz timestamp
    - `items[].receipt_vs_inference` → Distinct status pill
    - `items[].model_version` → Version chip
- **Happy path.** Displays authorized unit disease/image timeline distinguishing receipt-only vs inferred items.
- **Failure and edge states.**
    - *Loading.* Skeleton history cards.
    - *Empty.* No disease image history for this unit.
    - *Stale.* Stale list warning.
    - *Unknown.* Records lacking inference state labeled 'Receipt Only / Unanalyzed'.
    - *Degraded.* Failed thumbnail load renders placeholder without crashing.
    - *Unsupported.* Disabled in live Wave 1 until G01/G03 endpoints exist.
    - *Offline.* Cached metadata list only (no unencrypted image persistence if disallowed).
    - *Unauthorized.* 401/403 blocks image thumbnails completely.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Alt-text / semantic labels for thumbnails in EN/AR.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify unauthenticated state never renders cached private farm thumbnails.
- **Definition of done.** Authorized history gating and receipt-vs-inference distinction verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.


### Family H — Automation and alerts

#### SCR-H01 — Monitoring, Automation & Scheduler Status / حالة المراقبة والأتمتة والجدولة

- **Purpose.** Present automation scheduler state, durable job history (G02), and safe pause/stop intent presentation.
- **Journeys.** J3, J6. **Proposed route.** `/automation/status`.
- **Entry conditions.** Existing cultivation J3 or J6.
- **Role and scope boundary.** PROPOSED_MOCK_ONLY for durable scheduler/pause (G02); reads candidate /api/v1/integration/status & /api/v1/iot/status.
- **Inputs and validation.** pauseReason (optional) — Pause/stop requires explicit confirmation dialog.
- **Data sources.** current: `ep_v1_integration_status_get`, `ep_v1_iot_status_get`; proposed: `G02-AUTOMATION-STATUS-V1`, `G02-SCHEDULER-JOBS-V1`, `G02-AUTOMATION-PAUSE-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `OperationLifecycleTimeline`, `SafetyConfirmDialog`, `AgriStatusBanner`.
- **User actions.** Inspect job runs; (G02/Mock) Request safe automation pause/stop.
- **Response-to-view mapping.**
    - `scheduler.state` → Running / Paused / Unavailable
    - `jobs[]` → Job run timeline
    - `iot_status.mode` → Commissioning badge
- **Happy path.** Displays scheduler job history and safe pause intent flow (disabled in live Wave 1 until G02).
- **Failure and edge states.**
    - *Loading.* Skeleton status + job list.
    - *Empty.* No scheduled jobs recorded.
    - *Stale.* Stale heartbeat warning.
    - *Unknown.* Missed scheduler heartbeat -> 'Scheduler State Unknown'.
    - *Degraded.* Partial subsystem health notice.
    - *Unsupported.* Pause/scheduler mutation disabled in Wave 1 live candidate profile until G02.
    - *Offline.* Read-only cached status; pause/resume disabled.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Clear pause/stop confirmation modal with >=48dp targets.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify pause intent cannot be queued offline.
- **Definition of done.** Scheduler status and safe pause gating verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-H02 — Alerts, Incidents, Acknowledgement & Resolution / التنبيهات والحوادث والإقرار والحل

- **Purpose.** List farm/unit alerts and incidents with severity, UTC->local timestamps, acknowledgement, and resolution lifecycle.
- **Journeys.** J3, J6. **Proposed route.** `/alerts/incidents`.
- **Entry conditions.** Unit context selected.
- **Role and scope boundary.** PROPOSED_MOCK_ONLY (G04 required); no silent alert dismissal.
- **Inputs and validation.** severityFilter acknowledgementNote — Severity icon + text always paired; acknowledgement records actor + timestamp.
- **Data sources.** proposed: `G04-ALERTS-LIST-V1`, `G04-ALERTS-ACK-V1`, `G04-ALERTS-RESOLVE-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `AlertIncidentCard`, `AgriStatusBanner`.
- **User actions.** Filter by severity; Acknowledge alert (G04/Mock); Mark resolved (G04/Mock).
- **Response-to-view mapping.**
    - `alerts[].severity` → Critical/High/Medium/Low badge
    - `alerts[].status` → Open/Acknowledged/Resolved
    - `alerts[].created_at_utc` → Farm-tz timestamp
- **Happy path.** Displays active incidents, allows acknowledging/resolving under G04/Mock profile, and preserves audit trail.
- **Failure and edge states.**
    - *Loading.* Skeleton alert cards.
    - *Empty.* No active alerts or incidents.
    - *Stale.* Stale alert feed warning.
    - *Unknown.* Unknown severity defaults to High-attention neutral warning.
    - *Degraded.* Notification delivery failure flagged on incident card.
    - *Unsupported.* Disabled/unavailable badge in live Wave 1 until G04 backend exists.
    - *Offline.* Cached read-only alerts; ack/resolve disabled.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Non-color-only severity badges (shape/icon + text + contrast).
- **Negative acceptance tests (must fail the build if violated).**
    - Verify ack/resolve disabled in live Wave 1 without G04 and disabled offline.
- **Definition of done.** Alert lifecycle, non-color-only severity, and G04 gate verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-H03 — Notification Preferences & Provider Delivery Status / تفضيلات الإشعارات وحالة مزودي التوصيل

- **Purpose.** Configure alert delivery channels and surface explicit provider unavailability / delivery failures (no assumed FCM/WebSocket).
- **Journeys.** J3, J6. **Proposed route.** `/alerts/preferences`.
- **Entry conditions.** Authenticated G01/G04 session (or settings view).
- **Role and scope boundary.** PROPOSED_MOCK_ONLY (G04 required); FCM/WebSockets not established in Wave 1.
- **Inputs and validation.** channelToggles (in_app|sms|push) minimumSeverity — No live push token claimed without G04 provider registration.
- **Data sources.** proposed: `G04-NOTIF-PREFS-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `AgriStatusBanner`.
- **User actions.** Inspect provider availability; (G04/Mock) Update channel preferences.
- **Response-to-view mapping.**
    - `channels[].provider_status` → Available / Unavailable / Delivery Failed
    - `preferences` → Saved channel switches
- **Happy path.** Displays honest provider status and preference toggles (disabled in live Wave 1 until G04).
- **Failure and edge states.**
    - *Loading.* Skeleton toggles.
    - *Empty.* No external notification providers configured.
    - *Stale.* Stale preference sync notice.
    - *Unknown.* Unconfirmed delivery channel state marked Unknown.
    - *Degraded.* Delivery failure count/reason displayed explicitly.
    - *Unsupported.* Push/FCM/WebSocket marked Unavailable in Wave 1.
    - *Offline.* Read-only view; saving disabled.
    - *Unauthorized.* 401/403 handled cleanly.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** 48dp+ switch rows with explicit channel descriptions.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify app never claims live push notifications work when G04 is absent.
- **Definition of done.** Honest notification provider disclosure verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.


### Family I — Reports and settings

#### SCR-I01 — Scoped Histories & Reports / التقارير والسجلات المحددة بالنطاق

- **Purpose.** View/export scoped unit summaries across pre-planting, telemetry, irrigation accounting, ventilation audits, and disease advisories.
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/reports`.
- **Entry conditions.** Farm & unit selected.
- **Role and scope boundary.** PROPOSED_MOCK_ONLY (G01/G06 export) + local read-only summary.
- **Inputs and validation.** reportPeriod reportScope — Reports strictly scoped to active (farm, unit) and never mix units.
- **Data sources.** current: `ep_v1_profiles_crops_get`; proposed: `G01-REPORTS-EXPORT-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `AgriStatusBanner`.
- **User actions.** Select date window; Review summary sections; (G01/Mock) Export report.
- **Response-to-view mapping.**
    - `report.scope` → Farm/unit header
    - `report.generated_at_utc` → Timestamp
    - `report.sections[]` → Scoped summaries
- **Happy path.** Displays scoped summary report clearly distinguishing observed vs simulated vs advisory metrics.
- **Failure and edge states.**
    - *Loading.* Skeleton report sections.
    - *Empty.* No records in selected period.
    - *Stale.* Indicates snapshot timestamp.
    - *Unknown.* Unknown metrics preserved as '--'.
    - *Degraded.* Partial report sections marked incomplete.
    - *Unsupported.* Remote PDF/CSV export disabled until G01-REPORTS-EXPORT-V1.
    - *Offline.* Displays cached scoped snapshot if available.
    - *Unauthorized.* 401/403 prevents cross-farm data access.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Localized headings and RTL-safe tabular summary.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify switching farm/unit clears prior report view immediately.
- **Definition of done.** Scoped report isolation verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-I02 — Account & Application Settings / الحساب وإعدادات التطبيق

- **Purpose.** Central hub for account status, appearance/language, network/cache, authorized diagnostics, and component management.
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/settings`.
- **Entry conditions.** App shell mounted.
- **Role and scope boundary.** Local navigation hub; sensitive sub-screens enforce role/dev gates.
- **Inputs and validation.** Read-only hub.
- **Data sources.** current: `ep_v1_health_get`. **Availability class.** `CURRENT_OBSERVED_BOUNDED_RESPONSE`.
- **Required components.** `AgriPageHeader`, `AgriStatusBanner`.
- **User actions.** Open Language & Theme SCR-I03; Open Network & Cache SCR-I04; Open Diagnostics SCR-I05; Sign Out SCR-A04.
- **Response-to-view mapping.**
    - `session.summary` → Signed-in user or Dev Candidate banner
    - `app.version` → Build info
- **Happy path.** Routes cleanly to each settings sub-screen.
- **Failure and edge states.**
    - *Loading.* NOT_APPLICABLE: Static settings menu + local state.
    - *Empty.* NOT_APPLICABLE: Settings groups always present.
    - *Stale.* NOT_APPLICABLE: Local settings hub.
    - *Unknown.* Unknown session state shows Sign-In prompt.
    - *Degraded.* Shows offline/degraded indicator pill if backend unreachable.
    - *Unsupported.* Diagnostics / Component screens hidden or badged unless authorized.
    - *Offline.* Fully navigable offline.
    - *Unauthorized.* Authorized-only tiles gated.
    - *Error and retry.* Local sign-out/cache error toast if needed.
- **Accessibility and localization.** 48dp+ list tiles, trailing chevron mirrored in RTL.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify farmer role does not see unauthorized engineering/admin mutation actions.
- **Definition of done.** Settings hub navigation and gating verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-I03 — Language (EN/AR) & Theme (Light/Dark) Settings / إعدادات اللغة والمظهر

- **Purpose.** Switch and persist English LTR / Arabic RTL and Light / Dark / System theme independently at any time.
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/settings/appearance`.
- **Entry conditions.** Entered from SCR-I02.
- **Role and scope boundary.** Local preference only.
- **Inputs and validation.** locale (en|ar) themeMode (light|dark|system) — Independent persisted keys; changing one never resets the other.
- **Data sources.** local state only. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `LocaleThemeSelector`.
- **User actions.** Toggle Language; Toggle Theme.
- **Response-to-view mapping.**
    - `locale` → Active language
    - `themeMode` → Active theme
- **Happy path.** Live-updates UI directionality and theme immediately without losing route stack.
- **Failure and edge states.**
    - *Loading.* NOT_APPLICABLE: Synchronous local preference state.
    - *Empty.* NOT_APPLICABLE: Fixed options.
    - *Stale.* NOT_APPLICABLE: Local state.
    - *Unknown.* Corrupted stored key resets safely to default.
    - *Degraded.* NOT_APPLICABLE.
    - *Unsupported.* NOT_APPLICABLE.
    - *Offline.* Works offline.
    - *Unauthorized.* NOT_APPLICABLE.
    - *Error and retry.* Inline warning if storage write fails.
- **Accessibility and localization.** Immediate RTL/LTR and contrast-verified Light/Dark transition.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify toggling EN->AR preserves Dark mode; toggling Light->Dark preserves Arabic.
- **Definition of done.** 2x2 language x theme independence verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-I04 — Network, Help, Privacy & Cache Management / الشبكة والمساعدة والخصوصية وإدارة الذاكرة المؤقتة

- **Purpose.** Display active contract profile (Mock vs Candidate Live), base URL, TLS status, privacy boundaries, help docs, and manual read-only cache clear.
- **Journeys.** J1, J2, J3, J4, J5, J6. **Proposed route.** `/settings/network-cache`.
- **Entry conditions.** Entered from SCR-I02.
- **Role and scope boundary.** Never exposes global TLS bypass; never switches failing live backend to mock automatically.
- **Inputs and validation.** devProfileSwitch (dev builds only) — Production/release builds lock contractProfile to live.
- **Data sources.** current: `ep_v1_health_get`, `ep_v1_integration_status_get`. **Availability class.** `CURRENT_OBSERVED_BOUNDED_RESPONSE`.
- **Required components.** `AgriPageHeader`, `SafetyConfirmDialog`, `AgriStatusBanner`.
- **User actions.** Clear scoped read-only cache; Test backend reachability; View privacy/help notes.
- **Response-to-view mapping.**
    - `env.contractProfile` → Mock vs Candidate Live pill
    - `cache.entry_count` → Cached read-only items
- **Happy path.** Farmer inspects connection mode and clears cached read-only entries safely.
- **Failure and edge states.**
    - *Loading.* Reachability check spinner.
    - *Empty.* Cache count 0 items.
    - *Stale.* Shows oldest cached item timestamp.
    - *Unknown.* Unknown reachability until ping completes.
    - *Degraded.* TLS/certificate warning if invalid cert detected (never bypassed).
    - *Unsupported.* Dev mock-profile toggle hidden/disabled in release builds.
    - *Offline.* Offline status displayed; Clear Cache still works.
    - *Unauthorized.* NOT_APPLICABLE for cache clear.
    - *Error and retry.* Ping failure displays normalized error + Retry.
- **Accessibility and localization.** Clear explanation of read-only cache vs non-queued actuation.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify no 'Ignore SSL/TLS Errors' toggle exists anywhere.
- **Definition of done.** TLS integrity and manual profile separation verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-I05 — Authorized Diagnostics / التشخيصات المصرح بها

- **Purpose.** Show redacted client/API diagnostic logs, backend /api/v1/integration/status, and /api/v1/components for authorized support/engineering roles.
- **Journeys.** J3, J6. **Proposed route.** `/settings/diagnostics`.
- **Entry conditions.** Authorized role (or explicit dev build gate).
- **Role and scope boundary.** Read-only diagnostics; LogRedactor strips all tokens/headers/images; never exposes trusted-adapter secrets.
- **Inputs and validation.** Tokens/secrets strictly redacted as [REDACTED].
- **Data sources.** current: `ep_v1_integration_status_get`, `ep_v1_components_get`, `ep_v1_iot_contracts_get`, `ep_v1_workflow_dependencies_get`. **Availability class.** `CURRENT_SOURCE_BACKED_CANDIDATE`.
- **Required components.** `AgriPageHeader`, `AgriStatusBanner`.
- **User actions.** Inspect redacted logs; Copy sanitized diagnostic bundle.
- **Response-to-view mapping.**
    - `diagnostics.logs[]` → Redacted recent HTTP statuses & requestIds
    - `components` → Backend component status
- **Happy path.** Authorized engineer reviews redacted request IDs and backend component readiness.
- **Failure and edge states.**
    - *Loading.* Skeleton diagnostic cards.
    - *Empty.* No diagnostic events recorded in session.
    - *Stale.* Timestamped backend component snapshot.
    - *Unknown.* Unknown component state rendered verbatim.
    - *Degraded.* Shows degraded component warnings.
    - *Unsupported.* Hidden/blocked for standard Farmer role.
    - *Offline.* Local redacted ring buffer remains readable offline.
    - *Unauthorized.* 403 / non-authorized role blocked from opening screen.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Monospace LTR formatting for request IDs inside RTL layout.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify Bearer tokens and X-Agrisence-Trusted-Adapter-Token never appear unredacted in logs or export.
- **Definition of done.** Redaction and role gating verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

#### SCR-I06 — Proposed Component-Version Management / إدارة إصدارات المكونات المقترحة

- **Purpose.** Future G05 view of model/component versions and reload/rollout governance; read-only/blocked in Wave 1 farmer app.
- **Journeys.** J6. **Proposed route.** `/settings/components`.
- **Entry conditions.** Authorized admin/engineering role + G05 contract.
- **Role and scope boundary.** PROPOSED_MOCK_ONLY (G05); current /reload, /models/crops PUT/DELETE, /profiles PUT/DELETE are ENGINEERING_ADMIN_CONFIG_MUTATION and forbidden in farmer UI.
- **Inputs and validation.** Read-only visibility in Wave 1; mutation endpoints excluded from farmer app.
- **Data sources.** current: `ep_v1_components_get`, `ep_v1_models_registry_get`; proposed: `G05-COMPONENTS-ROLLOUT-V1`. **Availability class.** `PROPOSED_MOCK_ONLY`.
- **Required components.** `AgriPageHeader`, `AgriStatusBanner`.
- **User actions.** View active component versions.
- **Response-to-view mapping.**
    - `components[].version` → Active version
    - `components[].status` → Loaded / Unloaded / Blocked
- **Happy path.** Displays read-only version inventory and marks G05 rollout governance unavailable in Wave 1.
- **Failure and edge states.**
    - *Loading.* Skeleton component table.
    - *Empty.* No components reported.
    - *Stale.* Stale snapshot warning.
    - *Unknown.* Unknown version status labeled explicitly.
    - *Degraded.* Unloaded model components flagged.
    - *Unsupported.* Admin mutation endpoints (/reload, PUT, DELETE) permanently excluded from farmer UI.
    - *Offline.* Cached version snapshot read-only.
    - *Unauthorized.* Non-admin role receives 403 / access denied.
    - *Error and retry.* Error banner + Retry.
- **Accessibility and localization.** Accessible table with localized status pills.
- **Negative acceptance tests (must fail the build if violated).**
    - Verify /api/v1/models/reload and DELETE routes are never exposed as farmer buttons.
- **Definition of done.** Admin mutation exclusion and G05 proposal clarity verified.
- **Safety invariants (machine-checked flags).** `allow_preplant_actuation=false`, `allow_open_field_ventilation=false`, `window_a_and_b_independent=true`, `camera_upload_separate_from_inference=true`, `silent_mock_fallback_forbidden=true`.

## E. API integration

### E.1 The Flutter API surface is 23 routes, not 25

The source inventory marks **25** of the 57 mounted routes as development candidates (not production approved). Central's consumer boundary applies on top of that:

- `ep_v1_readings_post` (`POST /api/v1/readings`) and `ep_v1_readings_batch_post` (`POST /api/v1/readings/batch`) are **telemetry ingest** routes. They exist so devices and internal adapters can submit measurements. **They are not authorized Flutter farmer actions** and must not be called from the application: a farmer UI does not ingest telemetry, and a client that can write readings can forge the data the product then displays.
- Every engineering, simulation, trusted-adapter and legacy route stays excluded (32 routes by class, §E.2).

Therefore the application surface is **23 routes: 18 reads and 5 mutations**.

| | Count | Routes |
|---|---|---|
| inventory-eligible | 25 | 18 `GET` + 7 `POST` |
| not Flutter-consumable | −2 | `ep_v1_readings_post`, `ep_v1_readings_batch_post` |
| **Flutter surface** | **23** | 18 `GET` + 5 `POST` (`cycle`, `disease/predict`, `pre-planting/evaluate`, `workflow/evaluate`, `workflow/monitor`) |

**Correction carried in this package.** The R3 consumer index labelled `ep_v1_models_crops_get` (`GET /api/v1/models/crops`) as a mutation — a copy artifact from the adjacent `PUT` row. The pinned source defines it as a read (`api/app.py`, `@app.get("/api/v1/models/crops")`), and the inventory classifies it `ELIGIBLE_READ_ONLY_CANDIDATE` with `READ_ONLY_IDEMPOTENT` retry safety. This package corrects the label to **read-only** in `integration/CURRENT_API_CONSUMER_INDEX.md` and states the evidence; the historical source inventory is not altered, and the count of production-eligible routes stays `0/57`.

### E.2 Current route table (the 23 you may call)

All are `CURRENT_OBSERVED` or `CURRENT_SOURCE_DERIVED`. Not one of them carries a production approval: every `production_approved` flag is `false`. OpenAPI emits generic `{}` schemas for several of them, so treat those responses as untyped and validate defensively.

| Endpoint id | Method | Path | Screen consumers |
|---|---|---|---|
| `ep_root_get` | `GET` | `/` | — (no screen consumer) |
| `ep_v1_components_get` | `GET` | `/api/v1/components` | SCR-I05, SCR-I06 |
| `ep_v1_config_get` | `GET` | `/api/v1/config` | — (no screen consumer) |
| `ep_v1_cycle_post` | `POST` | `/api/v1/cycle` | SCR-D05 |
| `ep_v1_disease_predict_post` | `POST` | `/api/v1/disease/predict` | SCR-G03 |
| `ep_v1_guidance_coverage_get` | `GET` | `/api/v1/guidance/coverage` | SCR-G03 |
| `ep_v1_health_get` | `GET` | `/api/v1/health` | SCR-A01, SCR-I02, SCR-I04 |
| `ep_v1_image_guidance_by_crop_get` | `GET` | `/api/v1/image-guidance/{crop_type}` | SCR-G01, SCR-G02 |
| `ep_v1_integration_status_get` | `GET` | `/api/v1/integration/status` | SCR-A01, SCR-B01, SCR-H01, SCR-I04, SCR-I05 |
| `ep_v1_iot_status_get` | `GET` | `/api/v1/iot/status` | SCR-B03, SCR-D02, SCR-D03, SCR-E02, SCR-E04, SCR-F01, SCR-F02, SCR-F03, SCR-G01, SCR-H01 |
| `ep_v1_irrigation_state_get` | `GET` | `/api/v1/irrigation/state` | SCR-D01, SCR-D02, SCR-E01, SCR-E03 |
| `ep_v1_models_crops_get` | `GET` | `/api/v1/models/crops` | SCR-B05 |
| `ep_v1_models_get` | `GET` | `/api/v1/models` | SCR-D05 |
| `ep_v1_models_registry_get` | `GET` | `/api/v1/models/registry` | SCR-B05, SCR-D02, SCR-D05, SCR-G03, SCR-I06 |
| `ep_v1_pre_planting_evaluate_post` | `POST` | `/api/v1/pre-planting/evaluate` | SCR-B06, SCR-C01, SCR-C02, SCR-C03 |
| `ep_v1_profiles_crops_by_id_get` | `GET` | `/api/v1/profiles/crops/{crop_id}` | SCR-B05, SCR-C03 |
| `ep_v1_profiles_crops_get` | `GET` | `/api/v1/profiles/crops` | SCR-B04, SCR-B05, SCR-I01 |
| `ep_v1_providers_get` | `GET` | `/api/v1/providers` | SCR-B06, SCR-D01 |
| `ep_v1_sensors_mapping_get` | `GET` | `/api/v1/sensors/mapping` | SCR-B03, SCR-D03, SCR-D04 |
| `ep_v1_sensors_registry_get` | `GET` | `/api/v1/sensors/registry` | SCR-B03, SCR-D03 |
| `ep_v1_workflow_evaluate_post` | `POST` | `/api/v1/workflow/evaluate` | SCR-B06, SCR-C01, SCR-C02, SCR-D01, SCR-D02, SCR-D05, SCR-E01, SCR-F01 |
| `ep_v1_workflow_monitor_post` | `POST` | `/api/v1/workflow/monitor` | SCR-D01, SCR-D02 |
| `ep_v1_workflow_plan_get` | `GET` | `/api/v1/workflow/plan` | SCR-B02, SCR-B04 |
**Excluded by class (32 routes, never callable from Flutter):** `NOT_ELIGIBLE_ENGINEERING_ADMIN` (11), `NOT_ELIGIBLE_SIMULATION_READ_ONLY` (8), `NOT_ELIGIBLE_SIMULATION_MUTATION` (8), `NOT_ELIGIBLE_TRUSTED_ADAPTER_ONLY` (2), `NOT_ELIGIBLE_ENGINEERING_CONTRACT_ONLY` (1), `NOT_ELIGIBLE_UNTYPED_INTERNAL_RULE_BRIDGE` (1), `NOT_ELIGIBLE_LEGACY_HIDDEN` (1). The full rationale per route is `integration/CURRENT_API_CONSUMER_INDEX.md` §3 and `contracts/endpoint-inventory.json`.

### E.3 Proposed contracts (`G01`–`G06`, mock-only)

`27` versioned contracts, all `PROPOSED_MOCK_ONLY`, all exercised against the local mock, none implemented by a backend. Contract JSON Schemas live in `schemas/proposed/<CONTRACT_ID>/{request,success,pending,failure,unavailable,no-body}.json`; fixtures in `fixtures/proposed/`; the index in `contracts/proposed/contract-index.json`.

| Contract id | Method | Path | Group | Kind |
|---|---|---|---|---|
| `G01-AUTH-LOGIN-V1` | `POST` | `/api/v2/auth/login` | G01 | sync |
| `G01-AUTH-LOGOUT-V1` | `POST` | `/api/v2/auth/logout` | G01 | sync |
| `G01-AUTH-REFRESH-V1` | `POST` | `/api/v2/auth/refresh` | G01 | sync |
| `G01-DEVICES-LIST-V1` | `GET` | `/api/v2/units/{unit_id}/devices` | G01 | sync |
| `G01-FARMS-LIST-V1` | `GET` | `/api/v2/farms` | G01 | sync |
| `G01-IMAGE-HISTORY-V1` | `GET` | `/api/v2/units/{unit_id}/disease-images` | G01 | sync |
| `G01-MEMBERSHIPS-V1` | `GET` | `/api/v2/auth/memberships` | G01 | sync |
| `G01-REPORTS-EXPORT-V1` | `GET` | `/api/v2/units/{unit_id}/reports` | G01 | async |
| `G01-SESSIONS-LIST-V1` | `GET` | `/api/v2/units/{unit_id}/crop-sessions` | G01 | sync |
| `G01-UNITS-LIST-V1` | `GET` | `/api/v2/farms/{farm_id}/units` | G01 | sync |
| `G02-AUTOMATION-PAUSE-V1` | `POST` | `/api/v2/units/{unit_id}/automation/pause` | G02 | sync |
| `G02-AUTOMATION-STATUS-V1` | `GET` | `/api/v2/units/{unit_id}/automation/status` | G02 | sync |
| `G02-PUMP-INTENT-V1` | `POST` | `/api/v2/units/{unit_id}/irrigation/intent` | G02 | async |
| `G02-PUMP-STOP-V1` | `POST` | `/api/v2/units/{unit_id}/irrigation/stop` | G02 | sync |
| `G02-SCHEDULER-JOBS-V1` | `GET` | `/api/v2/units/{unit_id}/scheduler/jobs` | G02 | sync |
| `G02-TELEMETRY-HISTORY-V1` | `GET` | `/api/v2/units/{unit_id}/readings/history` | G02 | sync |
| `G02-VENT-INTENT-V1` | `POST` | `/api/v2/units/{unit_id}/ventilation/{window_id}/intent` | G02 | async |
| `G03-CAMERA-CAPTURE-STATUS-V1` | `GET` | `/api/v2/units/{unit_id}/camera/captures/{capture_id}` | G03 | async |
| `G03-CAMERA-CAPTURE-V1` | `POST` | `/api/v2/units/{unit_id}/camera/capture` | G03 | async |
| `G03-DISEASE-JOB-V1` | `GET` | `/api/v2/units/{unit_id}/disease/jobs/{job_id}` | G03 | async |
| `G03-IMAGE-UPLOAD-V1` | `POST` | `/api/v2/units/{unit_id}/disease/uploads` | G03 | sync |
| `G04-ALERTS-ACK-V1` | `POST` | `/api/v2/alerts/{alert_id}/acknowledge` | G04 | sync |
| `G04-ALERTS-LIST-V1` | `GET` | `/api/v2/units/{unit_id}/alerts` | G04 | sync |
| `G04-ALERTS-RESOLVE-V1` | `POST` | `/api/v2/alerts/{alert_id}/resolve` | G04 | sync |
| `G04-NOTIF-PREFS-V1` | `PUT` | `/api/v2/users/me/notification-preferences` | G04 | sync |
| `G05-COMPONENTS-ROLLOUT-V1` | `GET` | `/api/v2/admin/components/versions` | G05 | sync |
| `G06-PREPLANT-PERSIST-V1` | `POST` | `/api/v2/units/{unit_id}/pre-planting/records` | G06 | sync |
**Asynchronous contracts** (answer `202` with a pending body and must be polled): `G02-PUMP-INTENT-V1`, `G02-VENT-INTENT-V1`, `G01-REPORTS-EXPORT-V1`, `G03-CAMERA-CAPTURE-V1`. **Fourteen GETs are non-idempotent reads** — safe to repeat, but their responses are time-dependent, so a repeat is a new observation, not a cached fact (`G01-MEMBERSHIPS-V1`, `G01-FARMS-LIST-V1`, `G01-UNITS-LIST-V1`, `G01-DEVICES-LIST-V1`, `G01-SESSIONS-LIST-V1`, `G01-IMAGE-HISTORY-V1`, `G01-REPORTS-EXPORT-V1`, `G02-AUTOMATION-STATUS-V1`, `G02-SCHEDULER-JOBS-V1`, `G02-TELEMETRY-HISTORY-V1`, `G03-CAMERA-CAPTURE-STATUS-V1`, `G03-DISEASE-JOB-V1`, `G04-ALERTS-LIST-V1`, `G05-COMPONENTS-ROLLOUT-V1`).

> **G02 delivery limitation.** `G02-PUMP-INTENT-V1` returns `authorized_volume` as a measurement and the lifecycle; it does **not** carry a delivered-water quantity at any stage. Delivered water exists only on the mock's scenario-only operation record (`/mock/scenario/operations/{id}`). Do not bind a delivered quantity as if a contract supplied it (§I.2).

### E.4 DTO rules

1. **Nullability is data, not an accident.** `null` means unknown; parse into a nullable field and render "not available" with the reason code. `?? 0` is forbidden, as is `?? ''` for an enum.
2. **Unknown enums survive.** Map known values; keep unknown ones as `UnknownBackendEnum(raw)` and render "unrecognised value: `raw`" instead of crashing or silently defaulting.
3. **Timestamps.** Wire format is ISO-8601 UTC with `Z`. Parse with `DateTime.parse(...).toUtc()`; display in the farm timezone with a label; never store local time as if it were UTC.
4. **Units stay attached.** A quantity is `{value, unit, unit_status, state, reason_code, observed_at_utc}` where the contract declares a `measurement`. Display the unit the service sent; convert only for presentation and label the conversion.
5. **Provenance travels with the value.** Every rendered number knows its class (§A.6) and its `fetchedAtUtc`; the badge and the test both use it.
6. **Request bodies are typed and minimal.** Send exactly the declared fields. Unknown fields are rejected by the proposed contracts (prohibition) and ignored by the current FastAPI routes (422 on extras for typed models) — never "just send everything".

```dart
// Illustrative Dart (not compiled).
final class Measurement {
  const Measurement({required this.value, required this.unit, required this.unitStatus,
    required this.state, required this.reasonCode, required this.observedAtUtc});
  final double? value; final String? unit; final String unitStatus; final String state;
  final String? reasonCode; final DateTime? observedAtUtc;

  static Measurement fromJson(Map<String, Object?> j) => Measurement(
    value: (j['value'] as num?)?.toDouble(),      // null stays null
    unit: j['unit'] as String?,
    unitStatus: j['unit_status'] as String? ?? 'UNKNOWN',
    state: j['state'] as String? ?? 'UNKNOWN',
    reasonCode: j['reason_code'] as String?,
    observedAtUtc: j['observed_at_utc'] == null ? null : DateTime.parse(j['observed_at_utc']! as String).toUtc(),
  );
  bool get isKnown => state == 'KNOWN' && value != null;
}
```

### E.5 Sequences and asynchronous operations

- **Read → render.** One request per screen section; no fan-out storms; cancellable when the screen closes.
- **Evaluate → render.** `POST /api/v1/workflow/evaluate` and `/monitor` are synchronous advisory evaluations: show a blocking progress state, then results. Never retry automatically (they are non-idempotent evaluations with server work behind them).
- **Intent → lifecycle.** A `202` is a **submission**. Render the pending body (stage + `expires_at_utc`), then poll the operation record until a terminal stage (`CONFIRMED`, `FAILED`, `CANCELLED`) or expiry. Backoff: 2 s, 4 s, 8 s, capped at 15 s, with a visible "last checked" and a manual refresh. Stop on terminal state, on `404 RESOURCE_NOT_FOUND`, or when the screen closes.
- **Upload → receipt → job.** `POST /api/v1/...image` returns a **receipt** (`diagnosis_status: NOT_DIAGNOSED_RECEIPT_ONLY`, no inference id). The disease job is a separate identity: poll it separately, and never render the receipt as a diagnosis.
- **Report export.** `202` + poll; download only when the export is ready; never poll faster than the advertised cadence.

### E.6 Errors, retries and reconciliation

Eleven wire codes are declared across the 27 contracts. Normalize every HTTP and transport outcome into `AppFailure`:

| Wire code | Typical status | Meaning | Retry? | UI |
|---|---|---|---|---|
| `INVALID_INPUT` | 422 | a field is wrong or missing | no (fix input) | inline field errors + summary |
| `UNAUTHENTICATED` | 401 | no/invalid session | no | route to `SCR-A04` |
| `INVALID_CREDENTIALS` | 401 | wrong credentials | no | stay on sign-in, clear the password |
| `SESSION_EXPIRED` | 401 | session ended | once, after refresh | refresh then retry the original read once |
| `UNAUTHORIZED_SCOPE` | 403 | role/scope refusal | no | refusal banner; no retry loop |
| `RESOURCE_NOT_FOUND` | 404 | gone or wrong id | no | empty/deleted state, back navigation |
| `UNSUPPORTED_CAPABILITY` | 422/501 | capability not available | no | unsupported state with the reason |
| `CONFLICT` | 409 | state moved (already terminal) | no | refresh state, show "already finished" |
| `DUPLICATE_OPERATION` | 409 | idempotency key reused | no | show the original outcome, do not resubmit |
| `PROVIDER_DEGRADED` | 503 | upstream provider degraded | yes, bounded | degraded banner + retry affordance |
| `SERVICE_UNAVAILABLE` | 503 | service down | yes, bounded | offline-ish banner + retry |

Retry policy, exactly:

- **Reads:** retry once on transport failure with 500 ms jitter; never retry `4xx`; never retry a schema failure (that is a contract defect to report).
- **Mutations:** retry **only** with the same `X-Idempotency-Key`, and only on transport failure, `PROVIDER_DEGRADED` or `SERVICE_UNAVAILABLE`. A retry without a key is a duplicate operation waiting to happen.
- **Ambiguous outcome** (timeout, connection reset after send): **do not resend blindly**. Reconcile by re-reading the operation record or the list the mutation should have changed, then decide. Record the reconciliation in the log with the `X-Request-ID`.
- **Never** auto-retry a `422`, `403`, `404`, `409`.
- **Never** queue a mutation for later ("offline queue") — there is no such feature and it would actuate later without the user present.

### E.7 Offline read-only cache

- Cache only successful `GET` responses, keyed by `(profile, userId, farmId, unitId, endpointId, canonical query)`.
- Store `fetchedAtUtc` with every entry; render a **stale** state with the age; never present cached data as fresh.
- Never cache `POST` results as if they were server state.
- Purge the entire cache on logout, on profile switch, on farm/unit change, and on `SESSION_EXPIRED`.
- Offline mode is read-only. Actions that need the network render as unavailable with a clear reason; they are not queued.

### E.8 Security and diagnostics

- No global TLS bypass: `badCertificateCallback` must not be set to accept invalid certificates. There is no build flavour in which TLS verification is disabled.
- No secrets in the app: no administrative token, no `X-Agrisence-Trusted-Adapter-Token`, no API key. If you find one in the package, report it.
- Store the session token in platform secure storage (Keychain / Keystore / encrypted storage), never in `SharedPreferences` plain text, never in logs.
- Redact diagnostics: strip `authorization`, cookies, tokens, image bytes and personal data before writing to the ring buffer shown in `SCR-I05`.
- `X-Request-ID` on every request; show it in the error details so a failure can be traced without exposing internals.
- Never log request bodies of authentication or image-upload calls.

### E.9 Versioning and compatibility

- The package pins API `1.2.4` / OpenAPI `3.1.0` and proposed contract version `V1`. Proposed `V1` schemas are frozen for this handoff: a change is a new version, not an edit.
- A contract is compatible if it is additive (new optional field, new enum value you treat as unknown). Removing a field, renaming a key, changing a unit or narrowing an enum is **breaking**; the app must fail closed (unsupported banner) rather than guess.
- Record the exact contract version you built against in your `INTEGRATION_HANDOFF.md`, and re-run your contract tests against any newer package before claiming compatibility.
- The backend is authoritative for enum sets. Your mapper must have an `unknown` path for every enum you consume.

---

## F. Mock-first development

The mock is a single Python process (`mock/server.py`, version `3.0.0`) that implements all 27 proposed contracts plus the 23 current routes you may call, validates every response against the declared schema before sending, and can be driven through six journeys and twelve lifecycle scenarios.

### F.1 Install, start, check, stop

```bash
cd <package-root>
python3 -m venv .venv && . .venv/bin/activate
pip install "jsonschema==4.25.1"          # the mock's only third-party dependency
python mock/server.py --host 127.0.0.1 --port 8765 --mode both

curl -s http://127.0.0.1:8765/api/v1/health
curl -s http://127.0.0.1:8765/api/v1/integration/status
curl -s http://127.0.0.1:8765/mock/scenario/state       # what the mock currently believes
```

Stop with `Ctrl-C` (or `kill <pid>`); nothing is persisted to disk, so a restart is a clean state.

### F.2 Replay and scenario modes

| Mode | Selector | Behaviour |
|---|---|---|
| `replay` (default) | none | serves the `263` recorded synthetic fixtures deterministically; the same request returns the same recorded answer |
| `scenario` | `X-Mock-Mode: scenario` | derives sessions, scope refusals and operation lifecycles from synthetic state; `X-Mock-Fixture` is refused so a recorded answer cannot impersonate a generated one |

Journey context: `X-Mock-Journey: J1`…`J6`. Correlation: `X-Request-Id` on every call. Mutations: `X-Idempotency-Key` (a repeated key with a different body is refused as `DUPLICATE_OPERATION` / `CONFLICT`).

### F.3 Synthetic sessions, preconditions, reset

- Bearer token: `mock-access-token` (documented in `mock/README.md` with its variants: suspended membership, expired session, revoked session, other-owner session, foreign alert, farmer role). `GET /mock/scenario/session` tells you exactly what the token resolves to.
- Apply a precondition: `POST /mock/scenario/state` with `X-Mock-Scenario: apply-local-only`.
- Reset everything: `POST /mock/reset` with `X-Mock-Reset: reset-local-only`.
- Both control headers are deliberate: a stray call cannot reset or preconfigure a mock you did not mean to touch.

### F.4 Scenario-only surfaces (not product APIs)

| Surface | Method | Purpose |
|---|---|---|
| `/mock/scenario/session` | `GET` | which synthetic account/role/membership/farm/unit the bearer resolves to |
| `/mock/scenario/state` | `GET` | the full synthetic state: accounts, sessions, operations, windows, captures, uploads, jobs, alerts, scheduler, timeline |
| `/mock/scenario/state` | `POST` | apply a documented precondition (local-only header required) |
| `/mock/scenario/journeys` | `GET` | the journey catalogue as served |
| `/mock/scenario/operations/{id}` | `GET` | lifecycle record for an irrigation intent or a window intent |
| `/mock/scenario/lifecycles/{id}` | `GET` | lifecycle record for a capture, an inference job or an automation pause |
| `/mock/scenario/operations/{id}/advance` | `POST` | advance one deterministic stage (local-only header required) |

These are **test instrument panels**, versioned under `urn:agrisense:p2:mock:scenario`, and they are never part of the product's API surface. A screen that calls one is a defect. The only exception is a debug build's diagnostics screen (`SCR-I05`), which may show scenario state behind an explicit developer toggle.

### F.5 What the mock contains

| Thing | Count | Where |
|---|---|---|
| proposed contracts | 27 | `mock/scenarios.json` + `contracts/proposed/contract-index.json` |
| JSON Schemas | 128 | `schemas/proposed/` |
| synthetic fixtures | 263 | `fixtures/proposed/` |
| journeys | 6 (`J1`–`J6`, 208 ordered requests) | `mock/scenarios.json` |
| lifecycle scenarios | 12 (`L1`–`L12`) | `mock/scenarios.json`, `mock/SCENARIO_MATRIX.md` |
| preserved observed fixtures replayed | 9 | `fixtures/current/` |

### F.6 Representative exchanges (executed against the mock)

These are excerpts of real responses from `evidence/cp02b-r3/integration-examples.json` (208 exchanges). The full bodies are in that file; use them as fixtures for your DTO tests.

**Pre-planting persistence (`G06-PREPLANT-PERSIST-V1`, `201`)** — excerpt:

```json
{
  "contract": {
    "contract_id": "G06-PREPLANT-PERSIST-V1",
    "contract_version": "1.0.0",
    "schema_version": "1.0.0",
    "classification": "PROPOSED_MOCK_ONLY",
    "production_approved": false,
    "actual_backend_implementation_claim": false,
    "generated_at_utc": "2026-12-12T09:00:00Z"
  },
  "request_id": "req-r2b-000007",
  "correlation_id": "cor-00000253",
  "scope": {
    "scope_level": "UNIT",
    "farm_id": "farm-nile-delta-01",
    "unit_id": "unit-open-field-01",
    "environment": "open_field",
    "timezone": "Africa/Cairo",
    "window_id": null
  },
  "data": {
    "record": {
      "record_id": "rec-0001",
      "persisted_at_utc": "2026-12-12T09:00:00Z",
      "crop_session_id": "cs-lettuce-2026a",
      "selected_crop_id": "lettuce"
    },
    "suitability": {
      "verdict": "CONDITIONALLY_SUITABLE",
      "reason_code": "limiting_factors_present",
      "evaluated_at_utc": "2026-12-12T08:55:00Z",
      "advisory_only": true
    },
    "limiting_factors": [
      {
        "factor_code": "soil_ph",
        "severity": "LIMITING",
        "observed": {
  ... (truncated here; the full body is in evidence/cp02b-r3/integration-examples.json)
```

**Telemetry history read (`G02-TELEMETRY-HISTORY-V1`, `200`)** — excerpt, note the explicit `null` sample and its quality:

```json
{
  "contract": {
    "contract_id": "G02-TELEMETRY-HISTORY-V1",
    "contract_version": "1.0.0",
    "schema_version": "1.0.0",
    "classification": "PROPOSED_MOCK_ONLY",
    "production_approved": false,
    "actual_backend_implementation_claim": false,
    "generated_at_utc": "2026-12-12T09:00:00Z"
  },
  "request_id": "req-r2b-000026",
  "correlation_id": "cor-00000154",
  "scope": {
    "scope_level": "UNIT",
    "farm_id": "farm-nile-delta-01",
    "unit_id": "unit-open-field-01",
    "environment": "open_field",
    "timezone": "Africa/Cairo",
    "window_id": null
  },
  "data": {
    "unit_id": "unit-open-field-01",
    "sensor_id": "sen-bme280-01",
    "feature_key": "Tair",
    "unit": "°C",
    "unit_status": "EXPECTED_TRAINING_UNIT",
    "series": [
      {
        "timestamp_utc": "2026-12-12T08:55:00Z",
        "value": 26.1,
        "quality": "OK"
      },
      {
        "timestamp_utc": "2026-12-12T08:56:00Z",
        "value": 26.3,
        "quality": "OK"
      },
      {
  ... (truncated here; the full body is in evidence/cp02b-r3/integration-examples.json)
```

**Irrigation intent (`G02-PUMP-INTENT-V1`, `202`)** — a submission, not a delivery; `authorized_volume` is the only water quantity the contract carries:

```json
{
  "contract": {
    "contract_id": "G02-PUMP-INTENT-V1",
    "contract_version": "1.0.0",
    "schema_version": "1.0.0",
    "classification": "PROPOSED_MOCK_ONLY",
    "production_approved": false,
    "actual_backend_implementation_claim": false,
    "generated_at_utc": "2026-12-12T09:00:00Z"
  },
  "request_id": "req-r2b-000029",
  "correlation_id": "cor-00000119",
  "scope": {
    "scope_level": "UNIT",
    "farm_id": "farm-nile-delta-01",
    "unit_id": "unit-open-field-01",
    "environment": "open_field",
    "timezone": "Africa/Cairo",
    "window_id": null
  },
  "data": {
    "intent": {
      "intent_id": "int-0001",
      "crop_session_id": "cs-lettuce-2026a",
      "lifecycle": {
        "stage": "REQUESTED",
        "timestamps": {
          "requested_at_utc": "2026-12-12T09:00:00Z",
          "authorized_at_utc": null,
          "dispatched_at_utc": null,
          "acknowledged_at_utc": null,
          "confirmed_at_utc": null,
          "failed_at_utc": null,
          "cancelled_at_utc": null
        }
      },
      "expires_at_utc": "2026-12-12T09:15:00Z",
      "trigger": "MANUAL",
      "authorized_volume": {
        "value": 1500.0,
        "unit": "mL",
        "unit_status": "DOCUMENTED",
        "state": "KNOWN",
        "reason_code": null,
        "observed_at_utc": "2026-12-12T09:01:00Z"
      },
      "failure_code": null,
      "execution_authority": "BACKEND_ONLY",
      "client_direct_actuation_permitted": false
    }
  }
}
```

**Camera upload receipt (`G03-IMAGE-UPLOAD-V1`, `201`)** — a receipt, explicitly not a diagnosis:

```json
{
  "contract": {
    "contract_id": "G03-IMAGE-UPLOAD-V1",
    "contract_version": "1.0.0",
    "schema_version": "1.0.0",
    "classification": "PROPOSED_MOCK_ONLY",
    "production_approved": false,
    "actual_backend_implementation_claim": false,
    "generated_at_utc": "2026-12-12T09:00:00Z"
  },
  "request_id": "req-r2b-000062",
  "correlation_id": "cor-00000185",
  "scope": {
    "scope_level": "UNIT",
    "farm_id": "farm-nile-delta-01",
    "unit_id": "unit-greenhouse-01",
    "environment": "greenhouse",
    "timezone": "Africa/Cairo",
    "window_id": null
  },
  "data": {
    "upload": {
      "receipt_id": "rcp-0001",
      "capture_id": "cap-0001",
      "crop_session_id": "cs-tomato-2026a",
      "crop_id": "tomato",
      "received_at_utc": "2026-12-12T09:00:00Z",
      "content_type": "image/jpeg",
      "content_length_bytes": 245760,
      "sha256": "3a7bd3e2360a3d29eea436fcfb7e44c735d117c42d1c1835420b6b9942dd4f1b",
      "diagnosis_status": "NOT_DIAGNOSED_RECEIPT_ONLY",
      "inference_job_id": null,
      "integrity": {
        "state": "KNOWN",
        "reason_code": null
      }
    }
  }
}
```

**Disease job (`G03-DISEASE-JOB-V1`, `200`)** — a separate identity from the receipt, with abstention possible:

```json
{
  "contract": {
    "contract_id": "G03-DISEASE-JOB-V1",
    "contract_version": "1.0.0",
    "schema_version": "1.0.0",
    "classification": "PROPOSED_MOCK_ONLY",
    "production_approved": false,
    "actual_backend_implementation_claim": false,
    "generated_at_utc": "2026-12-12T09:00:00Z"
  },
  "request_id": "req-r2b-000065",
  "correlation_id": "cor-00000197",
  "scope": {
    "scope_level": "UNIT",
    "farm_id": "farm-nile-delta-01",
    "unit_id": "unit-greenhouse-01",
    "environment": "greenhouse",
    "timezone": "Africa/Cairo",
    "window_id": null
  },
  "data": {
    "job": {
      "job_id": "job-0001",
      "receipt_id": "rcp-0001",
      "capture_id": "cap-0001",
      "crop": {
        "crop_id": "tomato",
        "display_name": {
          "en": "Cucumber",
          "ar": "خيار"
        }
      },
      "state": "SUCCEEDED",
      "created_at_utc": "2026-12-12T09:00:00Z",
      "updated_at_utc": "2026-12-12T09:02:00Z",
      "failure_code": null
    },
    "prediction": {
      "label": {
        "raw_class": null,
        "display": null
      },
  ... (truncated here; the full body is in evidence/cp02b-r3/integration-examples.json)
```

**Automation state and scheduler (`G02-AUTOMATION-STATUS-V1`, `G02-SCHEDULER-JOBS-V1`, `200`)**:

```json
{
  "contract": {
    "contract_id": "G02-AUTOMATION-STATUS-V1",
    "contract_version": "1.0.0",
    "schema_version": "1.0.0",
    "classification": "PROPOSED_MOCK_ONLY",
    "production_approved": false,
    "actual_backend_implementation_claim": false,
    "generated_at_utc": "2026-12-12T09:00:00Z"
  },
  "request_id": "req-r2b-000039",
  "correlation_id": "cor-00000090",
  "scope": {
    "scope_level": "UNIT",
    "farm_id": "farm-nile-delta-01",
    "unit_id": "unit-open-field-01",
    "environment": "open_field",
    "timezone": "Africa/Cairo",
    "window_id": null
  },
  "data": {
    "scheduler": {
      "state": "RUNNING",
      "reason_code": null,
      "updated_at_utc": "2026-12-12T09:00:00Z",
      "paused_until_utc": null
    },
    "execution_authority": "BACKEND_ONLY",
    "client_direct_actuation_permitted": false
  }
}
```

**Alerts (`G04-ALERTS-LIST-V1`, `200`)** — excerpt; acknowledgement is not resolution:

```json
{
  "contract": {
    "contract_id": "G04-ALERTS-LIST-V1",
    "contract_version": "1.0.0",
    "schema_version": "1.0.0",
    "classification": "PROPOSED_MOCK_ONLY",
    "production_approved": false,
    "actual_backend_implementation_claim": false,
    "generated_at_utc": "2026-12-12T09:00:00Z"
  },
  "request_id": "req-r2b-000028",
  "correlation_id": "cor-00000206",
  "scope": {
    "scope_level": "UNIT",
    "farm_id": "farm-nile-delta-01",
    "unit_id": "unit-open-field-01",
    "environment": "open_field",
    "timezone": "Africa/Cairo",
    "window_id": null
  },
  "data": {
    "unit_id": "unit-open-field-01",
    "alerts": [
      {
        "alert_id": "alt-0001",
        "severity": "HIGH",
        "status": "OPEN",
        "category": "IRRIGATION",
        "title": {
          "en": "Irrigation intent awaiting confirmation",
          "ar": "طلب ري بانتظار التأكيد"
        },
        "detail": {
          "state": "KNOWN",
          "reason_code": null
        },
        "detail_text": {
          "en": "An irrigation intent was acknowledged but not confirmed.",
          "ar": "تم الإقرار بطلب الري دون تأكيد."
        },
  ... (truncated here; the full body is in evidence/cp02b-r3/integration-examples.json)
```

### F.7 Switching to an approved live transport later

1. Implement `LiveHttpContractAdapter` against the same `AgriTransport` interface, with the same DTOs and the same `AppFailure` normalization.
2. Add one compile-time profile (`approvedStaging`) and refuse to start if its base URI is empty — which is the case today.
3. Run your contract tests twice: once against `MockContractAdapter`, once against the live adapter with recorded responses. Identical assertions, different transport.
4. Never add a code path that falls back from live to mock on failure. A failing live service shows an error; it does not quietly become a simulation.

### F.8 Networking limits, stated honestly

- The mock binds loopback. On the **Android emulator** the host is `10.0.2.2`, not `127.0.0.1`; on the **iOS simulator** `127.0.0.1` works; on a **physical device** neither works without a tunnel you set up yourself. This package does not qualify any emulator, simulator or device, and it does not authorize exposing the mock beyond your machine.
- The mock speaks plain HTTP on loopback only. Do not disable TLS verification in the app to make something else work; if a target requires HTTPS, that target is not the mock.

### F.9 Sample client and conformance

```bash
python conformance/sample_contract_client.py --profile mock --port 8765 --journey all --reuse
python conformance/validate_cp02b_r3.py
python conformance/journey_runner_cp02b_r2b.py
```

`sample_contract_client.py` walks the journeys the way your app should: real requests, real assertions, no shortcuts. Use it as an executable specification when a document is ambiguous.

---

## G. Ordered team implementation plan

Seventeen milestones, in dependency order. Each one lists the inputs you need, what you actually build, the artifacts you hand back, the definition of done, the tests that must exist, and what would block you. **You can start at M1 today**; only M16 depends on an approval that does not yet exist.

### M1 — Source and toolchain preparation
- **Inputs:** this package, the chosen Flutter version, the mock's Python environment.
- **Build:** project skeleton, repository with branch protection, CI that runs analyze + test on every push.
- **Artifacts:** repository URL, branch list, CI configuration, `flutter doctor -v` output.
- **Done:** `flutter pub get` succeeds on a clean machine; CI is green on an empty test suite; the mock starts and answers `/api/v1/health`.
- **Positive tests:** bootstrap smoke test that asserts the app starts and reaches `SCR-A01`.
- **Negative tests:** a deliberately broken import fails CI.
- **Blocked by:** nothing.

### M2 — Architecture and dependency locking
- **Inputs:** `architecture/FLUTTER_APPLICATION_ARCHITECTURE.md`, this guide §B.
- **Build:** `lib/` tree from §B.4, DI wiring, the `ScreenState` union, `AgriTransport` interface, `AppFailure` hierarchy, error normalizer, log redactor.
- **Artifacts:** `pubspec.yaml`, `pubspec.lock`, `analysis_options.yaml`, architecture decision record for state management and router.
- **Done:** one transport interface with a passing fake; one normalizer with a table-driven test covering all 11 wire codes.
- **Positive tests:** normalizer maps each code and status; state union transitions.
- **Negative tests:** unknown enum does not crash; `null` number never becomes `0`.
- **Blocked by:** nothing.

### M3 — Agricultural theme and bilingual localization
- **Inputs:** `design/design-tokens.json`, `DESIGN_SYSTEM_AR_EN.md`, `l10n.yaml`.
- **Build:** `AppTheme` light/dark from tokens, `l10n.yaml` + `app_en.arb` / `app_ar.arb`, language and theme persistence, directionality handling.
- **Artifacts:** token-to-theme mapping, ARB keys list, screenshots of `SCR-A02` in 2×2.
- **Done:** `flutter gen-l10n` is clean; both locales render; `ar` shows RTL; contrast tests pass.
- **Positive tests:** 2×2 widget test; contrast assertions from the recorded pairs.
- **Negative tests:** a missing Arabic key fails the test (no silent English fallback in an Arabic UI).
- **Blocked by:** nothing.

### M4 — Typed DTOs and transport abstraction
- **Inputs:** `schemas/proposed/`, `contracts/openapi-current.json`, the example pack.
- **Build:** DTOs per screen feature, `MockContractAdapter`, request/response models for the 23-route surface, `X-Request-ID`, idempotency keys, timeouts.
- **Artifacts:** DTO test fixtures taken from `evidence/cp02b-r3/integration-examples.json`.
- **Done:** every DTO parses its fixture and round-trips; unknown fields tolerated on read; forbidden fields never sent.
- **Positive tests:** parse each fixture; assert nulls stay null.
- **Negative tests:** a response with a missing required key surfaces a contract failure, not a crash; a response with a new enum value maps to `UnknownBackendEnum`.
- **Blocked by:** nothing.

### M5 — Mock startup and smoke integration
- **Inputs:** §F, `mock/README.md`.
- **Build:** a test harness that starts the mock on a free port, waits for health, runs a scripted smoke call and shuts it down.
- **Artifacts:** harness source, captured logs, exit codes.
- **Done:** `flutter test integration_test` runs the smoke path against the mock with zero manual steps.
- **Positive tests:** health, integration status, crops catalogue.
- **Negative tests:** mock stopped → app shows the network-failure state, not a cached success.
- **Blocked by:** nothing.

### M6 — Onboarding and context selection
- **Inputs:** §D `SCR-A01`…`SCR-A05`, `SCR-B01`…`SCR-B06`.
- **Build:** splash/health, first-run preferences, safety onboarding, sign-in presentation, farm/unit/crop-session selection, guidance coverage, soil/weather form.
- **Artifacts:** screens, view-models, route guards, widget tests.
- **Done:** route guards block a unit-less screen; preferences persist; the beginner profile never exposes actuation.
- **Positive tests:** complete onboarding then reach a journey.
- **Negative tests:** open-field unit cannot navigate to `/ventilation/*`; no session → sign-in gate.
- **Blocked by:** real authentication (`G01`) — presentation only until it exists.

### M7 — Four pre-planting journeys (`J1`, `J2`, `J4`, `J5`)
- **Inputs:** `SCR-C01`…`SCR-C03`, `POST /api/v1/workflow/evaluate`, `POST /api/v1/pre-planting/evaluate`, `G06-PREPLANT-PERSIST-V1`.
- **Build:** evaluate form → results, selected-crop verdict, ranked alternatives list (server order), suitability detail, persistence state.
- **Artifacts:** screens, DTOs, tests per journey.
- **Done:** all four journeys complete end to end against the mock; ranking order is untouched; no actuation widget exists in these flows.
- **Positive tests:** J1/J2/J4/J5 happy paths from the example pack.
- **Negative tests:** a ranked list with a tampered client sort fails the test; persistence failure shows a retryable state without duplicating the evaluation.
- **Blocked by:** nothing (evaluate is current; persistence is proposed and mocked).

### M8 — Two existing-cultivation journeys (`J3`, `J6`) — monitoring shell
- **Inputs:** §D `SCR-D01`…`SCR-D05`.
- **Build:** open-field and greenhouse dashboards, sensor detail with provenance, historical series with table alternative, climate/R3/R4/R5 split.
- **Artifacts:** dashboards, chart component, provenance badges, tests.
- **Done:** J3 renders with ventilation entirely absent; J6 renders with rules split into independent cards.
- **Positive tests:** dashboard data from the pack; stale badge appears for cached data.
- **Negative tests:** a missing sensor sample renders as a gap, not zero; unknown quality is not shown as verified.
- **Blocked by:** current telemetry reads are untyped (`CURRENT_SOURCE_DERIVED`); history reads are proposed.

### M9 — Sensor and monitoring presentation
- **Inputs:** `GET /api/v1/sensors/registry`, `/sensors/mapping`, `/iot/status`, `/readings/history`.
- **Build:** devices and sensors lists, calibration/quality display, missing-data behaviour.
- **Artifacts:** list/detail screens, unit formatter tests.
- **Done:** raw pulses, lux and switch states render as raw facts with their limitation text.
- **Positive tests:** uncalibrated sensor shows the uncalibrated badge.
- **Negative tests:** the app cannot display a litre value derived from pulses.
- **Blocked by:** nothing.

### M10 — Irrigation and independent windows
- **Inputs:** §D `SCR-E01`…`SCR-E04`, `SCR-F01`…`SCR-F04`; `G02-PUMP-INTENT-V1`, `G02-PUMP-STOP-V1`, `G02-VENT-INTENT-V1`.
- **Build:** water safety panel, pump timeline, intent submission and polling, stop, window A and B as separate state machines with separate histories, interlocks/refusal display.
- **Artifacts:** screens, lifecycle controllers, tests.
- **Done:** a `202` renders as pending; confirmation appears only on a terminal `CONFIRMED`; stopping a terminal intent shows the refusal as "already finished".
- **Positive tests:** full lifecycle; window A confirmed while window B fails.
- **Negative tests:** no optimistic confirmation; no delivered volume invented; coupling A/B state fails a test.
- **Blocked by:** `G02` — proposed only; mock provides lifecycle.

### M11 — Camera and disease lifecycle
- **Inputs:** §D `SCR-G01`…`SCR-G04`; `G03-IMAGE-UPLOAD-V1`, `G03-DISEASE-JOB-V1`, `G03-CAMERA-CAPTURE-V1`.
- **Build:** capture request, upload with size/type validation, receipt display, job polling, image history.
- **Artifacts:** screens, upload controller, tests.
- **Done:** receipt and diagnosis are separate widgets with separate data; abstention renders with no label and no confidence.
- **Positive tests:** upload → receipt → job → result; abstained inference.
- **Negative tests:** receipt never shows a disease name; 15 MiB limit enforced client-side and by the service.
- **Blocked by:** `G03` — proposed; real inference is backend-side and not exposed to the client.

### M12 — Automation, alerts and notifications
- **Inputs:** §D `SCR-H01`…`SCR-H03`; `G02-AUTOMATION-STATUS-V1`, `G02-SCHEDULER-JOBS-V1`, `G04-ALERTS-LIST-V1`, `G04-ALERTS-ACK-V1`, `G04-ALERTS-RESOLVE-V1`, `G04-NOTIF-PREFS-V1`.
- **Build:** automation status, scheduler jobs, alert list with acknowledge and resolve, notification preferences with provider availability.
- **Artifacts:** screens, conflict handling, tests.
- **Done:** acknowledge ≠ resolve; conflicts render as state changes; provider degradation is visible.
- **Positive tests:** ack then resolve; duplicate ack returns the documented conflict.
- **Negative tests:** resolving an already-resolved alert does not produce a second success; no alert storm on retry.
- **Blocked by:** `G04` provider delivery is unconfigured — show availability honestly.

### M13 — History, reports and settings
- **Inputs:** §D `SCR-I01`…`SCR-I06`; `G01-REPORTS-EXPORT-V1`, `G01-IMAGE-HISTORY-V1`, current settings reads.
- **Build:** report request/export flow, history lists, settings hub, appearance/language, network/cache/privacy, diagnostics viewer.
- **Artifacts:** screens, export polling, tests.
- **Done:** reports export asynchronously with visible progress; settings persist; diagnostics are redacted.
- **Positive tests:** export `202` → ready; privacy screen clears the cache.
- **Negative tests:** no token or image bytes in the diagnostics log.
- **Blocked by:** `G01` for export and image history.

### M14 — Scope, error, offline and accessibility states
- **Inputs:** §E.6, §E.7, §C.6.
- **Build:** global error surface, scope-refusal surface, offline banner, stale/unknown/degraded states on every screen, accessibility pass.
- **Artifacts:** state matrix per screen, accessibility audit notes, screen-reader recordings.
- **Done:** every screen implements all nine states; every interactive element ≥48 dp; 200% text scale does not clip.
- **Positive tests:** state-sweep widget test per family.
- **Negative tests:** a screen lacking a state fails the sweep test.
- **Blocked by:** nothing.

### M15 — Unit, widget and integration testing
- **Inputs:** everything above.
- **Build:** test pyramid completion, golden tests where stable, integration journeys.
- **Artifacts:** raw logs with exit codes for `flutter test` and `flutter test integration_test`.
- **Done:** suites green on a clean checkout; flaky tests fixed, not quarantined silently.
- **Positive tests:** six journeys end to end.
- **Negative tests:** guard tests for pre-plant no-actuation and open-field no-ventilation.
- **Blocked by:** nothing.

### M16 — Approved live-adapter qualification (only when available)
- **Inputs:** an approved staging host, approved credentials model, `G01` auth contract — **none of which exist today**.
- **Build:** `LiveHttpContractAdapter` against the same interface; contract tests replayed against recorded live responses.
- **Artifacts:** adapter source, contract-compatibility matrix, live test logs.
- **Done:** identical assertions pass on both adapters; no fallback path exists.
- **Positive tests:** the full journey suite against the live adapter.
- **Negative tests:** live failure produces an error, never mock data.
- **Blocked by:** **approval**. Do not wait for it — everything else is already unblocked.

### M17 — Source handover and owner review
- **Inputs:** §H.
- **Build:** the complete delivery bundle: source, locks, tests, logs, matrices, docs.
- **Artifacts:** everything in `TEAM_DELIVERY_CHECKLIST.md`, checked off.
- **Done:** the owner can clone, configure, run, test and review without asking you a question.
- **Positive tests:** a clean-machine reproduction by someone who did not write the code.
- **Negative tests:** the bundle is rejected if it contains an APK without source, a missing lock file, a credential, or an untested mock integration.
- **Blocked by:** nothing.

**Can start immediately:** M1–M15, M17. **Requires approval:** M16 only.

---

## H. Mandatory team handover

The full, checkable list is `TEAM_DELIVERY_CHECKLIST.md`. The non-negotiables:

1. **Source, complete.** An accessible Git repository, the exact branch and commit you tested, all Dart source, assets, fonts with licences, and platform folders you actually support.
2. **Reproducible build.** `pubspec.yaml` **and** `pubspec.lock` committed; `analysis_options.yaml`; generated sources reproducible (`flutter gen-l10n`, any codegen) with the command recorded.
3. **Working bilingual app.** ARB files, language and theme persistence, 2×2 evidence (English/Arabic × light/dark) with screenshots and widget tests.
4. **Contracts honoured.** Typed DTOs, the 23-route surface respected (no ingest, no engineering/simulation/trusted-adapter route), fail-closed behaviour for the 18 unresolved fields.
5. **Tests that ran.** Unit, widget and integration test sources plus the raw logs and exit codes; `flutter analyze` output; `flutter doctor -v`.
6. **Builds that ran.** Real output for each supported target, with artifact identity (SHA-256) — not a claim.
7. **Matrices.** Screen → contract → test; device/emulator matrix; contract-version compatibility.
8. **Honest documentation.** `README.md`, `INTEGRATION_HANDOFF.md`, `CHANGELOG.md`, a file-integrity manifest, known deviations and unresolved decisions.
9. **No secrets.** No signing key, keystore, token, real user data, farmer data or owner database. Provisioning instructions instead of provisioning material.

**Rejected outright:** Figma-only, screenshots-only, APK-only, binaries-only deliveries, source without lockfiles, hardcoded credentials, an untested mock integration, partial work presented as complete, an app that cannot switch to the approved APIs, and anything claiming production readiness. A handover that contains signing keys, keystores or real farmer data is refused and the material is reported, not stored.

**How the owner reviews your delivery:** clone → check out the stated commit → `flutter pub get` → start the mock → `flutter analyze` → `flutter test` → `flutter test integration_test` → build one target → walk the six journeys on the device/emulator you named. If any step needs a question, the handover is incomplete.

**Reporting contract ambiguity:** endpoint id, contract id, expected vs actual JSON, package version, and a reproducible test that shows the mismatch.

---

## I. Remaining gaps and the approval process

### I.1 The 18 unresolved fail-closed bindings

These fields have no proven source in the pinned backend or in an approved proposed contract. The screen ships, the field renders `UNAVAILABLE`, and nothing is invented. The machine-readable source is `contracts/SCREEN_FIELD_BINDING_MATRIX.json` (`UNRESOLVED_FAIL_CLOSED`, 18 of 112 bindings).

| Screen / field | Purpose | Missing evidence | Required unavailable UI | Responsible dependency | Reopen condition |
|---|---|---|---|---|---|
| `SCR-C03` `factor_checks[]` | parameter vs optimal range rows | no proven response pointer or adapter in pinned observed fixtures; requires handler/service DTO review or an approved proposed schema | `UNAVAILABLE` (fail-closed) — hide the row block, show "not available yet" with a reason code; no inferred limits | General Central source/contract review | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: render the remaining suitability verdict and limiting factors that *are* proven; never invent ranges |
| `SCR-C03` `region_trust` | regional trust indicator | same: no proven wire pointer | `UNAVAILABLE` (fail-closed) — neutral placeholder, no badge colour | General Central review | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: do not use colour to imply trust |
| `SCR-C03` `limitations[]` | agronomic limitations list | same | `UNAVAILABLE` (fail-closed) — empty-state with reason, not an empty list pretending "none" | General Central review | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: distinguish "none reported" from "not available" |
| `SCR-D03` `sensor.type` | sensor type label | device records are proposed-only; no current typed field | `UNAVAILABLE` (fail-closed) — show sensor id only | G01 devices/sensors contract | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: never infer type from the id string |
| `SCR-D03` `sensor.calibration_status` | calibration state | no current or proposed typed field | `UNAVAILABLE` (fail-closed) — unavailable chip | future sensors contract | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: do not infer calibration from readings quality |
| `SCR-D03` `sensor.last_reading` | last reading time | proposed telemetry history only, per feature | `UNAVAILABLE` (fail-closed) — unavailable timestamp | G02 telemetry history | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: do not substitute "now" |
| `SCR-D05` `climate.buffer_ready` | buffer readiness | no typed field anywhere | `UNAVAILABLE` (fail-closed) — unavailable banner | future climate contract | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: never imply readiness from scheduler state |
| `SCR-D05` `branches.rule3` | ventilation branch status | proposed automation status does not expose branches | `UNAVAILABLE` (fail-closed) — hide branch chips | G02 automation status extension | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: do not derive branch state from alerts |
| `SCR-D05` `branches.rule4` | irrigation branch status | same | `UNAVAILABLE` (fail-closed) — hide | same | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: same |
| `SCR-D05` `branches.rule5` | disease branch status | same | `UNAVAILABLE` (fail-closed) — hide | same | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: same |
| `SCR-E01` `irrigation_state.tank_switches` | tank switch states | trusted-internal adapter only; excluded from the consumer surface | `UNAVAILABLE` (fail-closed) — unavailable panel | internal adapter decision | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: never derive tank percentage from a switch |
| `SCR-E01` `rule4.recommended_dose` | recommended dose | advisory dose is a trusted-adapter path (`/irrigation/confirmed-dose` excluded) | `UNAVAILABLE` (fail-closed) — unavailable dose card | contract review + safety approval | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: do not compute a dose in Flutter |
| `SCR-E02` `operation.expires_at_utc` | expiry time of an intent | the intent schema carries `expires_at_utc`, but the *binding* has no proven observation for this screen | `UNAVAILABLE` (fail-closed) — show the field only when the response proves it; otherwise unavailable | observed-fixture review | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: never count down to an invented expiry |
| `SCR-F01` `dwell_constraint` | dwell constraint | ventilation evaluation is simulation-only | `UNAVAILABLE` (fail-closed) — unavailable hint | future approved contract | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: no client-side dwell computation |
| `SCR-F01` `weather_safety` | weather safety gate | no typed field | `UNAVAILABLE` (fail-closed) — unavailable hint | future approved contract | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: never infer safety from local weather guesses |
| `SCR-F04` `interlocks[]` | interlock list | no typed field | `UNAVAILABLE` (fail-closed) — unavailable list | future approved contract | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: do not fabricate interlock names |
| `SCR-F04` `refusal_reasons[]` | refusal reasons | refusals exist as error codes, not as a typed list | `UNAVAILABLE` (fail-closed) — show the error message and code instead | error-model extension | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: map the declared code; do not invent extra reasons |
| `SCR-I02` `session.summary` | session summary card | no typed aggregate | `UNAVAILABLE` (fail-closed) — unavailable card | future reports contract | General Central publishes a contract field with a response pointer for this binding; then re-run the field-qualification checks and remove the fail-closed gate. Until then: do not aggregate on the client |

### I.2 Known limitations of the interface itself

| Limitation | Consequence | What is not happening |
|---|---|---|
| `G02-PUMP-INTENT-V1` carries no delivered-water quantity | screens show authorized volume + lifecycle only; delivered/uncertain exist only on the mock's scenario record | no invented delivery, no client-side litre calculation |
| The proposed operation lifecycle enum has no `PENDING`/`DENIED`/`STOPPED`/`EXPIRED` stage | those conditions appear as `REQUESTED`/`CANCELLED` with a refusal/failure code | no new enum member invented to make a screen tidy |
| Disease job discovery is scenario-only | the receipt carries no inference job id; the job is discovered through the mock's scenario surface | no client-invented job id |
| Scheduler recovery is mock-local | `automation/status` shows recovery as a mock event | no claim of durable backend scheduling |
| No offline-cache implementation exists yet | caching is your work, specified in §E.7 | no claim that offline mode is delivered |
| No mobile connectivity qualification | emulator/simulator/device behaviour is unverified | no claim that any platform was tested |
| No approved live authentication or staging endpoint | `approvedStaging` cannot be pointed anywhere | no staging execution, no credential |
| No production route approval | `0` of 57 routes are production-eligible | no production exposure claim |
| Livestock/irrigation physics beyond advisory | recommendations are advice | no claim of closed-loop control |

### I.3 Who approves what

- **General Central** owns the shared contracts: it approves any new or changed `G01`–`G06` contract, any backend route exposure, and any integrated acceptance across lanes.
- **The owner** owns physical safety, hardware commissioning, credentials and release.
- **This package's lane** owns the interface documentation, the mock and the qualifications in `conformance/`; it approves nothing on your behalf.
- **You** own the application and its evidence. A passing mock integration is not an acceptance of anything upstream.

### I.4 How contract change reaches you

1. A change request is filed with the contract id, the field, the reason and the affected screens.
2. General Central issues a new contract version; `V1` is never edited in place.
3. This package is re-issued with a new package version, a changelog entry, and an updated compatibility matrix.
4. You re-run your contract tests against the new fixtures and report the result. Until you do, your compatibility claim is the previous version.

### I.5 Versioning you must mirror

Package `0.1.0` → API `1.2.4` / OpenAPI `3.1.0` → proposed contracts `V1` → fixtures and schemas pinned by hash in `manifests/artifact-manifest.json`. Quote all four in your handover so a reviewer can reproduce you exactly.

### I.6 What to do when this guide is ambiguous

Do not guess and do not quietly choose. Report it: quote the section, name the contract or screen id, paste the expected and actual payloads, state the package version, and attach a failing test. Ambiguity reports are cheap; a silently invented field is expensive.

---

## Appendix 1 — Arabic RTL quick start and glossary

### البدء السريع بالعربية / Arabic quick start

مرحبًا بكم في حزمة التسليم الهندسية لتطبيق **AgriSense** بواجهة **Flutter**. النسخة `0.1.0` هي **مرشّح تسليم واجهات تطوير** وليست معتمدة للإنتاج، ولا تُعد دليلًا على وجود تطبيق Flutter منفّذ. المرجع العلمي الوحيد هو الخادم؛ والتطبيق يعرض القرارات ويلتقط المدخلات فقط.

1. **سلطة الخادم:** لا تُحسب قواعد التربة (`R1`) أو الملاءمة (`R2`) أو التهوية (`R3`) أو الري (`R4`) أو الأمراض (`R5`) داخل التطبيق، ولا تُرتَّب المحاصيل، ولا تُحسب كميات المياه.
2. **الرحلات الست (`J1`–`J6`):** الرحلات `J1` و`J2` و`J4` و`J5` هي مرحلة ما قبل الزراعة، ولا تعرض أي زر تشغيل فعلي. الحقل المكشوف (`J1`–`J3`) لا يعرض تهوية الصوبة إطلاقًا. في الصوبة القائمة (`J6`) تبقى قواعد التهوية والري والأمراض مستقلة، وتبقى **النافذة أ** و**النافذة ب** مستقلتين تمامًا.
3. **الصدق في البيانات:** القيمة المفقودة (`null`) تُعرض «غير متاح» ولا تتحول إلى صفر. الأمر المُرسَل ليس تأكيدًا فيزيائيًا. استلام الصورة ليس تشخيصًا. النبضات غير المعايرة لا تتحول إلى لترات، ومفاتيح العوامة لا تعطي نسبة خزان، واللوكس لا يتحول إلى `PPFD`، و`MQ135` ليس قياس `CO2`.
4. **اللغة والمظهر:** إعداد اللغة مستقل عن إعداد المظهر، ويجب اختبار الحالات الأربع (عربي/إنجليزي × فاتح/داكن). رموز الـ API والقيم المرسلة تبقى بالإنجليزية كما هي، ولا تُترجم داخل الطلبات.
5. **حدود الاستخدام:** لا تُستدعى مسارات الإدخال الهندسي أو المحاكاة أو مسارات المحوّل الموثوق، ولا تُستخدم مسارات إدخال القراءات (`/api/v1/readings`) من التطبيق. الأسطح التجريبية للـ mock (`/mock/...`) ليست واجهات منتج.
6. **التسليم:** يجب تسليم الشيفرة الكاملة مع `pubspec.lock` وسجلات الاختبار والبناء الفعلية، وليس ملف APK فقط أو لقطات شاشة.

### English technical glossary

| Term | Exact meaning in AgriSense V1 |
|---|---|
| `R1`…`R5` | backend rule families: soil baseline, crop suitability, greenhouse ventilation, irrigation, disease guidance |
| Window A / Window B | two physically independent greenhouse ventilation channels, each with its own state and history |
| `PROPOSED_MOCK_ONLY` | a proposed contract executed only against the local mock; no backend implements it |
| `CURRENT_OBSERVED` / `CURRENT_SOURCE_DERIVED` | captured from the running backend / read from pinned source |
| `UNRESOLVED_FAIL_CLOSED` | no proven source; the field must render unavailable |
| `measurement` | `{value, unit, unit_status, state, reason_code, observed_at_utc}`; `null` value means unknown |
| `authorized_volume` | the water an intent is authorized to use — not water that was delivered |
| receipt | server acknowledgement of an uploaded image; never a diagnosis |
| idempotency key | client-generated key making a mutation safely repeatable |
| reconciliation | re-reading state after an ambiguous mutation instead of resending it |
| scoped cache | read-only cache keyed by profile/user/farm/unit/endpoint/query, purged on identity change |
| `mockContract` / `approvedStaging` | the two compile-time profiles; the second has no host today |

---

## Appendix 2 — Document map and source pins

| Need | Authoritative file |
|---|---|
| this guide | `FLUTTER_TEAM_IMPLEMENTATION_AND_INTEGRATION_GUIDE.md` |
| delivery requirements | `TEAM_DELIVERY_CHECKLIST.md` |
| package identity, contract categories, pins | `CONTRACT_MANIFEST.json` (mirrors `manifests/contract-manifest.json`) |
| integrity of every file | `manifests/artifact-manifest.json` |
| current backend surface | `contracts/openapi-current.json`, `contracts/endpoint-inventory.json`, `schemas/current/` |
| proposed contracts | `contracts/proposed/contract-index.json`, `schemas/proposed/`, `fixtures/proposed/` |
| field ownership | `contracts/SCREEN_FIELD_BINDING_MATRIX.json`, `contracts/proposed/FIELD_REQUIREMENTS.json` |
| screens | `design/screen-contracts.json`, `SCREEN_FLOW_AND_CONFORMANCE_MATRIX.md`, `screens/family-*.md` |
| journeys | `design/journey-screen-map.json`, `design/NAVIGATION_AND_USER_FLOWS.md` |
| design system | `DESIGN_SYSTEM_AR_EN.md`, `design/design-tokens.json`, `design/localization-contract.json` |
| architecture | `architecture/FLUTTER_APPLICATION_ARCHITECTURE.md` |
| integration detail | `integration/FLUTTER_ADAPTER_CONTRACT.md`, `API_INTEGRATION_SEQUENCES.md`, `CURRENT_API_CONSUMER_INDEX.md`, `ERROR_AND_RETRY_POLICY.md`, `ENVIRONMENT_CONFIGURATION.md` |
| mock | `mock/README.md`, `mock/SCENARIO_MATRIX.md`, `mock/scenarios.json` |
| executed examples | `evidence/cp02b-r3/integration-examples.json` (208 exchanges) |
| conformance | `conformance/validate_cp03.py`, `validate_cp02b_r3.py`, `journey_runner_cp02b_r2b.py`, `sample_contract_client.py` |

**Source pins:** repository `abdelrahmanmohamedhafez7-droid/Agrisence`; backend base `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` (tree `2857740bc8733b6db5336f855138c854a476c451`); API `1.2.4`; OpenAPI `3.1.0` with SHA-256 `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8`; `57` mounted routes; `22` current OpenAPI component schemas; `9` observed fixtures.

---

## Appendix 3 — Commands you must be able to run

```bash
# Flutter
flutter --version
flutter doctor -v
flutter pub get
flutter gen-l10n
dart format --output=none --set-exit-if-changed .
flutter analyze
flutter test
flutter test integration_test
flutter build apk --debug            # and any other target you claim

# Mock (Python 3.10+)
python3 -m venv .venv && . .venv/bin/activate
pip install "jsonschema==4.25.1"
python mock/server.py --host 127.0.0.1 --port 8765 --mode both
curl -s http://127.0.0.1:8765/api/v1/health

# Package conformance (from the package root; needs jsonschema + pytest)
python conformance/validate_cp03.py
python conformance/validate_cp02b_r3.py
python conformance/journey_runner_cp02b_r2b.py
python conformance/sample_contract_client.py --profile mock --port 8765 --journey all --reuse
```

If one of these commands fails on your machine, that is a fact to report with its output — not something to work around silently.
