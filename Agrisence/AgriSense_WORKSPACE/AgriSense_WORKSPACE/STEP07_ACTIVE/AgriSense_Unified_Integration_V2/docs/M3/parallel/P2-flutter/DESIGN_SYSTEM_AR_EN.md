# AgriSense Bilingual Agricultural Design System (EN / AR, Light / Dark)

**Checkpoint:** `P2_CP02A_FLUTTER_ARCHITECTURE_AND_DESIGN`  
**Machine-Readable Tokens:** `design/design-tokens.json`  
**Localization Contract:** `design/localization-contract.json`

---

## 1. Visual Identity & Verified Color Contrast

The AgriSense design system establishes a legible, calm agricultural identity suitable for outdoor daylight inspection (`Light`) and low-light greenhouse/evening checks (`Dark`), anchored on the owner-approved base palette.

### 1.1 Owner Base Palette & Contrast Audit (WCAG 2.1)

| Theme | Role | Base Hex | Surface/Bg Pair | Calculated Ratio | Adjustment / Rule |
|---|---|---|---|---|---|
| Light | `bg_canvas` / `surface_primary` | `#F5F7F2` / `#FFFFFF` | `#172820` on `#FFFFFF` | **15.43:1** | Passes AAA (>=7.0:1). |
| Light | `text_primary` on `bg_canvas` | `#172820` on `#F5F7F2` | `#172820` on `#F5F7F2` | **14.31:1** | Passes AAA. |
| Light | `action_primary` | `#236345` | `#236345` on `#FFFFFF` | **7.14:1** | Passes AAA; `#FFFFFF` on `#236345` is **7.14:1**. |
| Light | `action_secondary` | `#507C39` | `#507C39` on `#FFFFFF` | **4.90:1** | Passes AA on `#FFFFFF`; **adjusted to `#42682E` (`5.69:1`)** when used as text/icon on `surface_secondary` (`#EDF2EA`) or tinted badges. |
| Light | `earth_accent` | `#95683E` | `#95683E` on `#FFFFFF` | **4.85:1** | Passes AA on `#FFFFFF`; **adjusted to `#7D532D` (`5.88:1`)** when used over `surface_secondary` (`#EDF2EA`). |
| Dark | `bg_canvas` / `surface_primary` | `#101B15` / `#1A2820` | `#E5EFE6` on `#1A2820` | **13.02:1** | Passes AAA (`#E5EFE6` on `#101B15` = **14.98:1**). |
| Dark | `action_primary` | `#9DDBAA` | `#9DDBAA` on `#1A2820` | **9.61:1** | Passes AAA; `#0E2618` on `#9DDBAA` = **10.04:1**. |
| Dark | `action_secondary` | `#C0D99B` | `#C0D99B` on `#1A2820` | **9.97:1** | Passes AAA; `#18240D` on `#C0D99B` = **10.52:1**. |
| Dark | `earth_accent` | `#D3AB78` | `#D3AB78` on `#1A2820` | **7.21:1** | Passes AAA; `#261909` on `#D3AB78` = **8.05:1**. |

### 1.2 Semantic State Tokens (Light & Dark Parity)

All semantic keys exist identically in `themes.light` and `themes.dark` in `design/design-tokens.json`:
- **Surfaces & Actions:** `bg_canvas`, `surface_primary`, `surface_secondary`, `surface_elevated`, `action_primary`, `on_action_primary`, `action_primary_container`, `action_secondary`, `action_secondary_text_safe`, `earth_accent`, `earth_accent_text_safe`.
- **Text & Borders:** `text_primary`, `text_secondary`, `text_muted` (7.19:1 Light / 7.32:1 Dark), `text_disabled`, `border_subtle`, `border_strong` (4.32:1 Light / 3.63:1 Dark, >=3.0:1 UI boundary), `focus_ring`.
- **Operational & Safety States:** `state_success_*`, `state_warning_*`, `state_error_*`, `state_info_*`, `state_stale_*`, `state_unknown_*`, `state_degraded_*`, `state_unavailable_*`, `safety_refusal_*`, `safety_pending_*`.
- **Sensor Quality & Charts:** `sensor_quality_verified`, `sensor_quality_uncalibrated`, `sensor_quality_suspect`, `sensor_quality_missing`; `chart_series_1_temp`, `chart_series_2_humidity`, `chart_series_3_soil_moisture`, `chart_series_4_threshold`, `chart_selected_highlight`.

> **Non-Color-Only Rule:** Color never stands alone. Every safety refusal, unknown confirmation, stale reading, uncalibrated sensor, authorization error, or offline state pairs **distinct icon + localized text label + accessible color contrast**.

---

## 2. Typography, Layout, Touch Targets & Responsiveness

- **Typography:** Proposed `Noto Sans` (Latin/EN) + `Noto Sans Arabic` (Arabic/AR) with `FontFeature.tabularFigures()` mandatory on all sensor metrics, water volumes, durations, and timestamps. Scale ranges from `display_sm` (`28sp`) down to `caption_sm` (`12sp`) with generous `1.35–1.5` line-height for Arabic diacritics/ascenders.
- **Spacing Grid:** `4dp` base unit (`xs=4`, `sm=8`, `md=12`, `lg=16`, `xl=24`, `xxl=32`). Page margins `16dp` on compact phones (`<=599dp`), `24dp` on tablet/desktop (`>=600dp`).
- **Border Radius & Elevation:** `sm=8dp`, `md=12dp`, `lg=16dp`, `pill=999dp`; flat (`0dp`), card (`1dp` + `1dp` `border_subtle`), sticky bar (`2dp`), modal (`6dp`).
- **Touch Targets & Safety Spacing:** Every interactive button, chip, toggle, and list tile is minimum `48x48dp`. Destructive or physical-control triggers maintain at least `12dp` separation from primary read actions.
- **Responsive Navigation:** Bottom `NavigationBar` (`<=599dp`), vertical `NavigationRail` (`600–1023dp`), expanded `NavigationDrawer` (`>=1024dp`). Multi-column dashboard grids (`1` col phone, `2` cols tablet, `3` cols desktop) always keep Window A and Window B side-by-side or stacked as **two strictly separate cards**.

---

## 3. Reusable Component Library Specification (17 Required Components)

1. **Navigation Bar (`AgriNavShell`):** Adaptive bottom bar / rail / drawer showing localized destination labels, active environment indicator (`Open Field` vs `Greenhouse`), and hiding/disabling unavailable sections (e.g. hiding `Ventilation` on open-field units).
2. **Page Header (`AgriPageHeader`):** Active farm -> plot/greenhouse -> crop-session breadcrumb, environment badge (`open_field` | `greenhouse`), contract mode pill (`DEV MOCK` / `CANDIDATE LIVE` when non-prod), and overall data freshness pill.
3. **Farm & Crop Cards (`FarmUnitCard`, `CropSessionCard`):** Displays unit ID, environment type, crop name (`en`/`ar`), catalog eligibility vs trained-model availability pill (never conflating the two), and active session status.
4. **Sensor Metric Card (`SensorMetricCard`):** Renders sensor label, numeric value (or `-- (unavailable)` when `null`, never `0`), explicit unit (`°C`, `%`, `lx`, raw `pulse`), sensor provenance (`indoor_bme280`, `bh1750_lux`, `mq135_gas_index`, `float_switch`, `flow_pulse`), and quality badge.
5. **Freshness & Quality Indicators (`FreshnessQualityBadge`):** Four explicit visual+text states: `Fresh` (within cadence), `Stale` (`state_stale_*` + age), `Uncalibrated` (`state_warning_*`, e.g., raw flow pulses / MQ135 proxy), and `Unavailable/Suspect` (`state_unknown_*` / `state_error_*`).
6. **Time-Series Chart (`AgriTimeSeriesChart`):** Uses `chart_series_*` tokens, preserves gap breaks (`null` timestamps never interpolate to `0`), always keeps LTR time axis progression with explicit timestamp tooltips, and offers a "View as accessible table" toggle.
7. **Soil & Crop Suitability Indicator (`SuitabilityIndicatorCard`):** Displays Rule 1/2 verdict (`suitable` / `conditional` / `unsuitable` / `unsupported`), limiting factors list, scientific limitations banner, and explicit **Advisory Only — No Actuation** badge.
8. **Operation Lifecycle Timeline (`OperationLifecycleTimeline`):** Renders strict state progression: `requested` -> `authorized` -> `dispatched` -> `acknowledged` -> `confirmed` OR `unknown` / `refused` / `expired`. Pending/dispatched states use `safety_pending_*` with spinner/clock icon and **never** green checkmarks.
9. **Independent Window Cards (`VentilationWindowCard`):** Two completely separate instances (`Window A` and `Window B`). Each shows its own requested target, confirmed vs `unknown` position, last command expiry, dwell timer, and separate history link.
10. **Irrigation Dose & Water-Accounting Card (`IrrigationAccountingCard`):** Displays Rule 4 recommendation separately from Rule 3/5, plus distinct rows for `Requested Dose`, `Reserved Water`, `Delivered Water`, and `Uncertain / Unreconciled Water` (when flow is uncalibrated or interrupted).
11. **Camera Capture & Inference Status Card (`CameraInferenceStatusCard`):** Two physically separated sections: (a) **Capture & Upload Receipt** (`requested` -> `captured` -> `uploaded_receipt_only`) and (b) **Rule 5 Disease Inference** (`queued` -> `running` -> `advisory_result` / `abstained` / `unsupported` / `validation_blocked`), explicitly warning that upload receipt is **not** a diagnosis.
12. **Alert & Incident Cards (`AlertIncidentCard`):** Displays severity icon + text (`critical`, `high`, `medium`, `low`), UTC->farm local timestamp, affected unit/window/pump, acknowledgement state, and resolution metadata.
13. **Loading Skeletons (`AgriLoadingSkeleton`):** Structural shimmer/placeholder blocks preserving card geometry without layout shift and never substituting zeroed numeric telemetry.
14. **Empty States (`AgriEmptyState`):** Explains why no records exist (e.g., no readings yet, no active alerts) with safe secondary recovery action (`Refresh`, `Enter Soil Data`).
15. **Error & Offline Banners (`AgriStatusBanner`):** Distinguishes `Offline` (read-only cache notice + disabled controls), `Unauthorized (401/403)`, `Validation Error (422)`, `Backend Degraded (5xx)`, and `Safety Interlock Refusal`.
16. **Confirmation & Unavailable-Action Dialogs (`SafetyConfirmDialog`, `UnavailableFeatureDialog`):** Requires explicit user confirmation summarizing scope, units, duration, and interlock preconditions for valid control intents, or explains why a proposed/blocked G01–G06 feature cannot execute yet.
17. **Language & Theme Controls (`LocaleThemeSelector`):** Independent persisted controls for `Language` (`English LTR` / `العربية RTL`) and `Theme` (`Light` / `Dark` / `System`).

---

## 4. English LTR & Arabic RTL Localization Specification

### 4.1 `l10n.yaml` Configuration Proposal
```yaml
arb-dir: lib/l10n
template-arb-file: app_en.arb
output-localization-file: app_localizations.dart
untranslated-messages-file: build/untranslated_l10n.json
nullable-getter: false
```

### 4.2 RTL & Formatting Rules
- **Directional Mirroring:** Navigation arrows, drawer chevrons, leading icons, and progress timelines flip horizontally in `ar` (`Directionality.rtl`). Charts, numeric coordinates, unit symbols alongside Latin symbols (`pH`, `°C`), and ISO/identifier badges remain readable without mangling sign or order.
- **Wire Enum Preservation:** Backend JSON enums (`tomato`, `cucumber`, `open_field`, `greenhouse`, `requested`, `dispatched`, `confirmed`, `unknown`, `disabled`) are **never** translated before sending HTTP requests; they are mapped to localized display strings strictly in the presentation layer.
- **Date, Time & Numbers:** Parse backend wire timestamps as **UTC ISO-8601**, convert to the farm's configured timezone (`tzName`), and show relative freshness (`{age}`) alongside local time. Missing numbers render as `--` (never `0`). Units (`°C`/`°م`, `L`/`لتر`, `mL`/`مل`, `lx`/`لوكس`, `s`/`ث`, `min`/`دقيقة`) are always explicitly labeled.
- **Representative Strings:** Complete EN + AR pairs for navigation, form labels, buttons, validation, loading/empty states, unsupported features, safety refusal, unknown physical state, session expiry, offline/stale telemetry, date/time/numbers, and units are maintained in `design/localization-contract.json` (`37` synchronized keys).

### 4.3 Mandatory `2 Languages x 2 Themes` Test Matrix

Every screen and shared component must pass automated widget verification across all four combinations before future implementation acceptance:
1. `en` (LTR) + `Light`
2. `en` (LTR) + `Dark`
3. `ar` (RTL) + `Light`
4. `ar` (RTL) + `Dark`
