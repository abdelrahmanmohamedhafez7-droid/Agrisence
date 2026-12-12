# AgriSense Flutter Team Implementation and Integration Guide

**Document Status:** `DEVELOPMENT_DRAFT_CP02A_ONLY` — **NOT READY FOR EXTERNAL TEAM RELEASE OR PRODUCTION DEPLOYMENT** (`lane_accepted=false`, `project_accepted=false`, `external_team_released=false`).  
**Checkpoint:** `P2_CP02A_FLUTTER_ARCHITECTURE_AND_DESIGN`  
**API Contract Version:** `1.2.4` (`OpenAPI 3.1.0`, `48` paths, `56` OpenAPI operations + `1` hidden `GET /health` = `57` registered backend routes, **`0` routes currently approved for production UI exposure**).

---

## Immutable Source Identity

| Artifact / Anchor | Exact Pin |
|---|---|
| Repository | `abdelrahmanmohamedhafez7-droid/Agrisence` |
| Pinned Backend Base Commit | `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3` |
| Pinned Backend Base Tree | `2857740bc8733b6db5336f855138c854a476c451` |
| Published CP01-R4 Entry | `28b9fabcc47a5a9cc627799a7107b39a89ba6f87` (`tree 8c7f1b325b70daea41f97ee0cd56acf8e950b557`) |
| P2 Owned Root | `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P2-flutter/` |
| OpenAPI Snapshot SHA-256 | `8c86923bf41a9c2d5d220ca948dafe1fb1dc46c963aa5a8faeda5089df431cf8` (`contracts/openapi-current.json`) |

---

## Table of Contents

1. [Arabic RTL Quick-Start / دليل البدء السريع بالعربية](#1-arabic-rtl-quick-start--دليل-البدء-السريع-بالعربية)
2. [English Technical Terminology Glossary](#2-english-technical-terminology-glossary)
3. [Full Product Explanation & Scientific Domain Context](#3-full-product-explanation--scientific-domain-context)
4. [Backend vs Flutter Responsibility Boundaries](#4-backend-vs-flutter-responsibility-boundaries)
5. [Six-Journey Architecture (J1–J6)](#5-six-journey-architecture-j1j6)
6. [Application Structure & Setup Guidance](#6-application-structure--setup-guidance)
7. [Bilingual Agricultural Design System (EN LTR / AR RTL, Light / Dark)](#7-bilingual-agricultural-design-system-en-ltr--ar-rtl-light--dark)
8. [Navigation Tree & Screen Implementation Contracts (40 Screens)](#8-navigation-tree--screen-implementation-contracts-40-screens)
9. [Current vs Proposed (`G01`–`G06`) Capability Boundaries](#9-current-vs-proposed-g01g06-capability-boundaries)
10. [Reserved Sections — Pending CP02B & CP03 (Not Yet Complete)](#10-reserved-sections--pending-cp02b--cp03-not-yet-complete)

---

## 1. Arabic RTL Quick-Start / دليل البدء السريع بالعربية

مرحبًا بكم في الدليل الهندسي لتطبيق **AgriSense** بواجهة **Flutter** (مرحلة التصميم والمعمارية `CP02A`). هذا المستند مسودة تطويرية غير مطروحة بعد للإطلاق الإنتاجي، ولا يمنح أي صلاحية لتشغيل المعدات الفيزيائية أو النشر الإنتاجي.

### المبادئ الأساسية لفريق Flutter:
1. **الخادم هو المرجع الوحيد للعلم والقرار (`Backend Authority`):** لا تقم أبدًا بحساب قواعد التربة والري والتهوية والأمراض (`Rule 1` إلى `Rule 5`) أو ترتيب المحاصيل أو كميات المياه داخل تطبيق Flutter. التطبيق يعرض قرارات الخادم ويلتقط مدخلات المستخدم بشكل آمن فقط.
2. **فصل البيئات والرحلات الست (`J1`–`J6`):**
   - رحلات **ما قبل الزراعة** (`J1`, `J2`, `J4`, `J5`) استشارية فقط ولا تعرض أي أزرار لضخ المياه أو فتح النوافذ.
   - رحلات **الحقل المكشوف** (`J1`, `J2`, `J3`) لا تعرض شاشات أو أدوات تهوية الصوب الزراعية إطلاقًا.
   - في **الصوبة الزراعية القائمة** (`J6`)، تبقى مسارات التهوية (`Rule 3`) والري (`Rule 4`) وصحة المحصول (`Rule 5`) مستقلة تمامًا، كما تبقى **النافذة أ (`Window A`)** و**النافذة ب (`Window B`)** مستقلتين بالكامل.
3. **الصدق الفيزيائي وسلامة البيانات:**
   - القيمة المفقودة (`null`) تُعرض `-- (غير متوفر)` ولا تتحول إلى `0`.
   - الأمر المطلوب أو المُرسَل (`requested` / `dispatched`) لا يعني أبدًا تأكيدًا فيزيائيًا (`confirmed`).
   - استلام الخادم لصورة الورقة (`SCR-G02`) لا يعني تشخيص المرض (`SCR-G03`).
   - النبضات غير المعايرة (`YF-S401`) لا تتحول إلى لترات، ومفاتيح العوامة لا تتحول إلى نسبة مئوية للخزان، وقراءة `BH1750` (لوكس) لا تتحول إلى `PPFD` أو `Iglob`، و`MQ135` لا يُعرض كتركيز `CO2` فعلي.
4. **دعم ثنائي اللغة والمظهر (`EN LTR / AR RTL` × `Light / Dark`):** إعداد اللغة مستقل تمامًا عن إعداد المظهر، ويجب التحقق من المصفوفة الرباعية (`2x2`) لجميع الشاشات مع الحفاظ على رموز الـ API الإنجليزية كما هي داخل طلبات HTTP دون ترجمتها.

---

## 2. English Technical Terminology Glossary

| Term | Exact Meaning in AgriSense V1 |
|---|---|
| **Rule 1 (`R1`)** | Backend pre-planting baseline soil/environment suitability evaluation. |
| **Rule 2 (`R2`)** | Backend crop suitability verdict (`plant_selected_crop`) or ranked alternatives (`recommend_crop`). |
| **Rule 3 (`R3`)** | Backend greenhouse ventilation advisory and weather/dwell safety evaluation (`greenhouse` only; never `open_field`). |
| **Rule 4 (`R4`)** | Backend irrigation water recommendation (independent branch; open-field evaluation requires explicit software simulation opt-in). |
| **Rule 5 (`R5`)** | Optional confidence-bounded disease advisory guidance (never a certified diagnosis, pesticide prescription, or actuation trigger). |
| **Window A / Window B** | Two physically independent greenhouse ventilation servo resources (`SG90`), each requiring separate requested vs confirmed/unknown tracking and separate histories. |
| **Trusted Adapter Token** | Internal backend header (`X-Agrisence-Trusted-Adapter-Token`) used for server-side authoritative irrigation writes; **forbidden** inside Flutter client code. |
| **Scope Partition (`farm`, `plot`)** | Resource partitioning identifiers on backend APIs; **not** tenant authentication or RBAC authorization. |
| **Catalog vs Model Pipeline** | Crop profile existence (`20` profiles: `18` enabled, `2` archived `wheat`/`maize`, `9` greenhouse-compatible) is distinct from trained ML model availability (`tomato` and `cucumber` only). |
| **Contract Profile (`mock` vs `live`)** | Explicit DI selection between dev mock contract fixtures (CP02B) and live candidate backend; live failures **never** fall back silently to mock data. |

---

## 3. Full Product Explanation & Scientific Domain Context

AgriSense is a precision-agriculture advisory and monitoring system supporting both **open-field plots** and **controlled greenhouses**. This Wave 1 contract package exposes the pinned backend (`API 1.2.4`) alongside explicit gap-qualified future contracts (`G01`–`G06`).

### What the Backend Actually Supports Today vs What Is Pending
1. **Crop Catalog (`GET /api/v1/profiles/crops`):** Contains **20** profiles (`18` enabled; `wheat` and `maize` disabled/archived; `9` enabled profiles mark `greenhouse` compatibility).
2. **Climate Forecasting (`tomato` and `cucumber` only):** Requires **6 chronological samples** at **5-minute cadence**, **10 ordered features** (`Tair`, `Rhair`, `CO2air`, `VentLee`, `Ventwind`, `Tout`, `Rhout`, `Windsp`, `Rain`, `Iglob`), and predicts a **10-minute horizon**.
   - **Tomato:** Uses GRU for humidity and **`persistence_fallback`** for deployed temperature because CatBoost temperature evaluation did not beat persistence (CatBoost remains diagnostic only and must never be labeled as the deployed temperature forecast).
   - **Cucumber:** Uses a `122`-engineered-feature LightGBM/XGBoost/ExtraTrees pipeline.
   - All other crops fail closed (no cross-crop fallback).
3. **Disease Image Models (`tomato v1` and `cucumber v1` only):**
   - `cucumber v1`: EfficientNet-B0 + YOLO11n selective ROI fusion, `6` classes, confidence unit `percent`, status `development_only_external_validation_pending`.
   - `tomato v1`: EfficientNet-B0, `10` classes, confidence unit `probability`, status `validation_blocked_development_only`.
   - Input accepts validated JPEG/PNG with server-side EXIF orientation handling.
4. **Hardware & IoT State (`GET /api/v1/iot/status`):** Owner hardware BOM v2 is **`RECORDED_NOT_COMMISSIONED`** (`mode="disabled"`, `actuation_enabled=false`). Physical pumps, relays, servos, and ESP32-CAM are **BLOCKED** pending commissioning.
5. **Known Sensor Limitations:**
   - Single `BME280`: indoor only — cannot supply simultaneous outdoor weather; pressure is not a climate model feature.
   - `BH1750`: measures lux only — **never** convert to `Iglob` or PPFD without an approved scientific calibration contract.
   - `YF-S401`: pulse-to-litre calibration is unverified — uncalibrated counts remain raw pulses.
   - Two float switches: discrete low/high states only — **never** display tank percentage.
   - `MQ135`: uncalibrated gas proxy — **never** label as genuine measured CO₂ ppm.

---

## 4. Backend vs Flutter Responsibility Boundaries

| Concern | Backend Owner (`Agrisence` API) | Flutter Client Responsibility |
|---|---|---|
| Scientific rules (`R1`–`R5`), thresholds, crop rankings | **Sole Authoritative Compute** | Display returned verdicts, scores, limiting factors, and disclaimers verbatim. |
| ML climate & disease inference | **Sole Authoritative Compute** | Validate basic file/form constraints, upload inputs, display version/confidence/caveats. |
| Authorization, tenant isolation, role enforcement | Authoritative once `G01` implemented (absent in Wave 1) | Present login/role gates cleanly; never trust `farm`/`plot` strings as security. |
| Telemetry formatting & missing-data safety | Emits UTC ISO-8601 + raw values/`null` | Parse UTC, format in farm timezone, show `--` for `null` (never `0`), preserve native units. |
| Hardware safety & lifecycle state | Tracks `requested -> authorized -> dispatched -> acknowledged -> confirmed/unknown` | Render timeline accurately; never promote `dispatched` to `confirmed` or simulate actuation. |
| Offline resilience | N/A | Scoped **read-only** `GET` cache annotated with `fetchedAtUtc`; **zero** offline actuation queues. |

---

## 5. Six-Journey Architecture (`J1`–`J6`)

Every workflow request to `POST /api/v1/workflow/evaluate` (`ep_v1_workflow_evaluate_post`) maps deterministically to `(environment, scenario)`:

1. **`J1` (`open_field` + `plant_selected_crop`):** Pre-planting evaluation for one selected crop. `Rule 1 -> weather_context -> Rule 2`. No ventilation, no actuation.
2. **`J2` (`open_field` + `recommend_crop`, `crop=null`):** Pre-planting ranked alternatives. `Rule 1 -> weather_context -> Rule 2`. Server-ordered ranks, no actuation.
3. **`J3` (`open_field` + `monitor_existing_crop`):** Existing open-field monitoring. `Rule 1 -> weather_context -> Rule 4 (optional, explicit simulation opt-in) -> disease_model -> Rule 5 (optional)`. **Rule 3 greenhouse ventilation is permanently hidden and route-blocked.**
4. **`J4` (`greenhouse` + `plant_selected_crop`):** Pre-planting suitability inside a greenhouse (`greenhouse_observations` / `greenhouse_capability` optional). **No pump or Window A/B actuation.**
5. **`J5` (`greenhouse` + `recommend_crop`, `crop=null`):** Pre-planting ranked greenhouse crop alternatives. Catalog greenhouse flag != ML pipeline support. No actuation.
6. **`J6` (`greenhouse` + `monitor_existing_crop`):** Existing greenhouse monitoring. `Rule 1 -> climate_model (6 cadenced readings, tomato/cucumber) -> Rule 3 (ventilation) -> Rule 4 (irrigation) -> disease_model -> Rule 5 (optional)`. Rules 3, 4, and 5 remain independent branches; Window A and Window B remain independent resources.

Full navigation wireflows and route guards are defined in `design/NAVIGATION_AND_USER_FLOWS.md` and `design/journey-screen-map.json`.

---

## 6. Application Structure & Setup Guidance

The complete reference architecture is specified in `architecture/FLUTTER_APPLICATION_ARCHITECTURE.md`:

- **Structure:** Feature-first layering under `lib/app/`, `lib/core/`, `lib/features/`, `lib/l10n/`, `test/`, `integration_test/`, and `assets/`.
- **Adapter Isolation:** Screens depend strictly on pure `domain` repository interfaces. `LiveHttpContractAdapter` and `MockContractAdapter` (to be implemented in CP02B) share the exact same domain entities. **Live HTTP failures never fall back to mock fixtures.**
- **Scoped Read-Only Cache:** Keyed by `(contractProfile, userId, farmId, unitId, endpointId, canonicalQuery)`. Purged completely on logout or user/profile switch. Never stores `POST`/`PUT`/`DELETE` mutations.
- **Security & Diagnostics:** No global TLS bypass (`badCertificateCallback`), no hardcoded admin/adapter tokens, and mandatory `LogRedactor` scrubbing auth headers, tokens, and image payloads before storing in the local ring buffer (`SCR-I05`).
- **External Team SDK Obligation:** CP02A intentionally avoids pinning arbitrary "latest" pub package versions. The external team must select, pin, and report their Flutter SDK version, Dart SDK version, supported OS targets, `pubspec.yaml`, and committed `pubspec.lock`.

---

## 7. Bilingual Agricultural Design System (`EN LTR / AR RTL`, `Light / Dark`)

Detailed tokens, contrast audits, 17 reusable components, and ARB strings live in `DESIGN_SYSTEM_AR_EN.md`, `design/design-tokens.json`, and `design/localization-contract.json`:

- **Contrast-Verified Palette:** Anchored on owner-approved Light (`#F5F7F2`, `#FFFFFF`, `#236345`, `#507C39` adjusted to `#42682E` on tinted containers, `#95683E` adjusted to `#7D532D` on tinted containers, `#172820`) and Dark (`#101B15`, `#1A2820`, `#9DDBAA`, `#C0D99B`, `#D3AB78`, `#E5EFE6`) palettes, all passing WCAG AA/AAA (`>=4.5:1` text, `>=3.0:1` boundaries).
- **Non-Color-Only Encoding:** Every warning, refusal, stale, unknown, or blocked state combines icon + localized text + contrast.
- **Localization (`l10n.yaml`):** `app_en.arb` (template, LTR) and `app_ar.arb` (RTL) with `37` synchronized foundational keys covering navigation, soil/climate forms, buttons, validation, empty/loading, unsupported features, safety refusals, unknown physical states, session expiry, offline/stale telemetry, farm-timezone date/time, and units. Wire enum tokens are **never** translated in HTTP payloads.
- **Independent Preferences & `2x2` Matrix:** Language (`en`/`ar`) and Theme (`light`/`dark`/`system`) persist independently (`SCR-A02`, `SCR-I03`) and must pass widget tests across all four `2x2` combinations (`en_light`, `en_dark`, `ar_light`, `ar_dark`).

---

## 8. Navigation & Screen Implementation Contracts (`40` Screens)

All **40** screens across Families **A–I** are specified in `design/screen-contracts.json`, `SCREEN_FLOW_AND_CONFORMANCE_MATRIX.md`, and `screens/family-a-bootstrap-onboarding.md` .. `screens/family-i-reports-settings.md`:

- **A (`SCR-A01..A05`):** Splash/health, first-run preferences, safety onboarding, G01 login/session-expiry, membership/role.
- **B (`SCR-B01..B06`):** Farm, plot/greenhouse, devices, crop sessions, crop catalog (separate from ML support), soil/weather form.
- **C (`SCR-C01..C03`):** J1/J4 selected crop, J2/J5 ranked alternatives, suitability details/limitations (zero actuation).
- **D (`SCR-D01..D05`):** J3 open-field dashboard, J6 greenhouse dashboard, sensor detail/provenance, historical series/table, climate & R3/R4/R5 split.
- **E (`SCR-E01..E04`):** Water safety/R4, pump operation timeline (`SIMULATION_ONLY`), reserved/delivered/uncertain water accounting, scheduled intent/stop (`BLOCKED`).
- **F (`SCR-F01..F04`):** Ventilation overview (`J6` only), independent Window A (`SCR-F02`), independent Window B (`SCR-F03`), interlocks & requested-vs-confirmed audit (`SCR-F04`).
- **G (`SCR-G01..G04`):** Camera capture request, upload & server receipt ONLY (`SCR-G02`), Rule 5 inference lifecycle/limitations (`SCR-G03`), access-controlled image history (`SCR-G04`).
- **H (`SCR-H01..H03`):** Automation/scheduler status, alerts/incidents & ack/resolve, notification preferences & honest provider availability.
- **I (`SCR-I01..I06`):** Scoped reports, settings hub, appearance/language, network/cache/privacy, authorized redacted diagnostics, proposed G05 component-version view.

Every screen defines entry conditions, authorization boundaries, components, inputs/units, current + proposed contract IDs, field mappings, happy path, all 9 failure/edge states (`loading`, `empty`, `stale`, `unknown`, `degraded`, `unsupported`, `offline`, `unauthorized`, `error_and_retry`), accessibility/localization, negative acceptance tests, and Definition of Done.

---

## 9. Current vs Proposed (`G01`–`G06`) Capability Boundaries

- **Corrected CP01 Route Status (`contracts/endpoint-inventory.json`):** `57` registered backend routes; **`0` routes have `ui_exposure_eligible_for_production=true`** (25 previous candidate flags corrected to `false` in CP01 final review; `POST /api/v1/workflow/evaluate` clarified as verified strictly for negative `extra_forbidden` HTTP 422 rejection).
- **Only `8` safe read-only GETs + `1` negative POST 422** have runtime-observed verification (`fixtures/current/`, `9` sanitized fixtures).
- **Simulation & Engineering Exclusion:** `SIMULATION_ONLY` (`pump-simulation`, `vent-simulation`), `ENGINEERING_ADMIN_CONFIG_MUTATION` (`/reload`, `PUT`/`DELETE`), `TRUSTED_INTERNAL_ADAPTER_ONLY` (`/irrigation/confirmed-dose`, `PUT /irrigation/state`), and `LEGACY_COMPATIBILITY_HIDDEN` (`GET /health`) are strictly gated/excluded from farmer execution.
- **Versioned Proposed Contracts (`G01`–`G06`):** `27` explicitly versioned future `PROPOSED_MOCK_ONLY` contracts are mapped in `design/screen-contracts.json` for G01 (auth/RBAC/farms), G02 (scheduler/history/intents), G03 (camera/upload/async inference), G04 (alerts/notifications), G05 (component rollout), and G06 (workflow persistence).

---

## 10. Reserved Sections — Pending CP02B & CP03 (Not Yet Complete)

> **INCOMPLETE / RESERVED:** The following chapters are intentionally reserved for subsequent checkpoints (`CP02B` and `CP03`) and **must not** be treated as implemented or released during `CP02A`:

- **Section 10.1 — Complete Mock Adapter & Contract Client (`PENDING — CP02B`):** Full mock repository implementations, deterministic fixture loader, and live HTTP client wrapper.
- **Section 10.2 — Future Fixture Schemas (`G01`–`G06`) (`PENDING — CP02B`):** Proposed JSON schemas and mock payload fixtures strictly segregated from `fixtures/current/`.
- **Section 10.3 — Full Integration Sequences (`PENDING — CP02B / CP03`):** End-to-end multi-step sequence diagrams and mock-server replay scenarios across J1–J6.
- **Section 10.4 — Runtime Client Conformance Tooling (`PENDING — CP02B / CP03`):** Dart/Flutter contract test harness and golden `2x2` snapshot checks.
- **Section 10.5 — External Team Implementation Checklist (`PENDING — CP03`):** Final handoff readiness checklist for external Flutter engineering execution.
- **Section 10.6 — Build & Delivery Checklist (`PENDING — CP03`):** Release flavor, signing, TLS pinning, and Central acceptance sign-off criteria.

## R1A field binding qualification / تأهيل ربط الحقول
راجع `contracts/SCREEN_FIELD_BINDING_MATRIX.json` قبل ربط أي واجهة بالاستجابة. تسعة حقول فقط طابقت لقطة استجابة حالية؛ الحقول غير المحسومة تظهر كغير متاحة، وليست صفراً. تفضيلات اللغة والمظهر محلية وليست حقول API. لا تستخدم سجل المكونات كإذن تحكم.

The 112 screen mappings are design requirements, not 112 backend DTO fields. Nine pointers occur in isolated observed responses; one local `crop_id` alias copies observed `/crops/*/id`, five are proposed device-local state properties, 61 require future approved mock-only contracts and 36 remain unavailable. See `contracts/proposed/FIELD_REQUIREMENTS.json` for untyped future requirements; do not decode them as live wire responses. `health.version` and `integration.component_registry` are the SCR-A01 observed spellings; registry presence never grants actuation authorization. No scientific derivation or mock fallback is permitted in widgets.

### CP02B-R2B progress (mock qualification complete; integration chapters still reserved)

The loopback mock now has two explicit modes. Replay mode reproduces the 263 recorded synthetic fixtures deterministically (255 matched, 8 explicit replay-only disposals, 0 failed, 263 schema-validated, 9/9 observed replays). Scenario mode adds synthetic state: sessions, roles, membership, farm/unit scope, operation lifecycles, captures, receipts, inference jobs, alerts and the scheduler. All eight former replay-only refusals are now produced from that state, and the six journeys in `mock/scenarios.json` run end to end (208 ordered loopback requests across J1–J6 and twelve lifecycle scenarios, 0 failing steps).

What this qualifies: the mock adapter's contract behaviour and the synthetic journey scripts, measured by `conformance/validate_cp02b_r2b.py` (43/43 controls) and `conformance/test_cp02b_r2b.py`.

What this does **not** qualify: Flutter screens or widgets, offline caching, retry queues, real hardware, real inference, staging connectivity, CP03 chapters, external team execution or any production approval. Section 10 remains reserved; R3 integration qualification has not started. See `mock/README.md`, `mock/SCENARIO_MATRIX.md` and `evidence/cp02b-r2b/` for measured results and residual limits.
