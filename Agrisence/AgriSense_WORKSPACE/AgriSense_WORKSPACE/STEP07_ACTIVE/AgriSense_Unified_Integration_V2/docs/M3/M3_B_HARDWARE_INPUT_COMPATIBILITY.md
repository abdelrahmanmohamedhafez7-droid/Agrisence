# M3-B — Hardware Input Compatibility Audit

**Branch:** `arena/m3-b-ai-integration`
**Date:** 2026-11-22 (UTC)
**Status:** audit only — **no hardware is connected**. No actuator is energized. No device is claimed functional.
**Scope:** every physical/logical hardware component the repository models — sensors (indoor, outdoor, soil, light, tank, flow) and actuators (vent, pump) — with the safety semantics the code enforces.

> **Source-of-truth note (honest):** the owner's 13-item hardware list is NOT machine-readable in the repository (no config file or manifest enumerates the 13 components as a flat list). The default `config/sensors_registry.json`, `config/feature_mapping.json`, `rules/rule1_soil_analysis.py` (ZTS-3002 map), `rules/rule3_dynamic.py` (vent), `rules/rule4_dynamic.py` (pump/tank/flow), and `iot/` (ESP32) together enumerate every hardware surface the code actually treats. The table below covers all of those surfaces, grouped so the owner can map each row to their list; anything not in the repository is explicitly NOT claimed.

---

## 1. Verification categories used here

| Category | Meaning |
|---|---|
| `CODE_ONLY_NO_HARDWARE` | Code models the input path; no physical device is connected or commissioned. |
| `SYNTHETIC_INPUT_PATH` | The code path is exercised with synthetic/test inputs (e.g. `POST /api/v1/readings` with in-memory readings); not with a live sensor. |
| `DISABLED_DESIGN` | Hardware boundary deliberately disabled (production default). |
| `UNVERIFIED_SPEC` | No machine-readable specification or datasheet is in the repo; compatibility is claimed only over the code contract. |

---

## 2. Sensor components

| # | Component | Where modeled | Contract / unit / range | Data path | Status |
|---|---|---|---|---|---|
| 1 | **Indoor temperature sensor (Tair)** | `config/feature_mapping.json` (`legacy_indoor_payload`, key `Tair`); `config/settings.py`; `models/prediction_pipeline.py` | `°C`, expected training unit; envelope ± envelope `Tair ∈ [-50, 60] °C` | `POST /api/v1/readings` → format merge → `_buffer_for` → climate pipeline | `CODE_ONLY_NO_HARDWARE` (no device connected; synthetic test payloads used in this milestone) |
| 2 | **Indoor relative humidity sensor (Rhair)** | same as Tair | `%RH`, expected training unit; envelope `0–100 %RH` | same | `CODE_ONLY_NO_HARDWARE` |
| 3 | **Indoor CO2 sensor (CO2air)** | same | `ppm`, expected training unit | same | `CODE_ONLY_NO_HARDWARE` (Rule 3 CO2 factor; advisory) |
| 4 | **Indoor vent-state indicators (VentLee, Ventwind)** | same | `unit_status: training_unit_not_documented` (training unit unknown — do NOT assume m/s or %) | same | `UNVERIFIED_SPEC` — unit undocumented |
| 5 | **Outdoor temperature sensor (Tout)** | `config/feature_mapping.json` (`client_external_payload`, `weather_api`) | `°C`; `expected_training_unit` | `POST /api/v1/readings` external block → merged sensor data | `CODE_ONLY_NO_HARDWARE`; live weather provider `weather_api` MUST NOT be enabled before units/encoding are verified (`must_be_verified_before_provider_activation`) |
| 6 | **Outdoor relative humidity sensor (Rhout)** | same as Tout | `%RH`; expected training unit | same | `CODE_ONLY_NO_HARDWARE`; `weather_api` provider same precondition as Tout |
| 7 | **Outdoor wind-speed sensor (Windsp)** | same | `unit_status: training_unit_not_documented` (undocumented) | same | `UNVERIFIED_SPEC` — unit undocumented |
| 8 | **Rain sensor (Rain)** | same | `training_encoding_not_documented` (rain encoding undocumented) | same | `UNVERIFIED_SPEC` — encoding undocumented |
| 9 | **Global irradiance sensor (Iglob)** | same | `W/m²`; `not_interchangeable_with_lux_or_ppfd` | same | `CODE_ONLY_NO_HARDWARE` |
| 10 | **Soil moisture/temperature/EC/pH — ZTS-3002 Modbus reader** | `rules/rule1_soil_analysis.py` (`raw_registers` map 0x0000–0x0008); `config/sensors_registry.json` (`soil_moisture` optional sensor) | soil_moisture `%VWC` (0–100), soil_temperature `°C` (−40–80, sign-extended), ec `µS/cm` (0–20000), ph (3–9), NPK `mg/kg` (0–2999); salinity/TDS non-negativity only (no trusted range) | optional sensor; Rule 1 input; `np_mode` honestly labelled `ec_derived_placeholder` / `device_reported_unverified` / `independent_sensor` / `lab_tested` | `CODE_ONLY_NO_HARDWARE` — no live Modbus transport; no hardware connected |
| 11 | **Soil temperature (ZTS-3002 0x0001)** | same as row 10 | `°C`, sign-extended from 16-bit (−32768..32767 → /10) | same | `CODE_ONLY_NO_HARDWARE` |
| 12 | **Light sensor — PPFD (µmol/m²/s)** | `rules/rule3_dynamic.py` (`ppfd_series`; max_gap_s=900, max_ppfd=3000, expected=86400); `config/sensors_registry.json` (`ppfd_sensor` optional sensor); `services/persistence.py` (`add_light_samples`; flat table 30-day retention); `api/app.py` (context → store → light_history) | `µmol/m²/s`, `expected training unit`; **normalized via `light_conversion.py` only from lux via explicit conversion metadata — lux never used as PPFD (explicit reject)** | `POST /api/v1/readings`? No: `POST /api/v1/cycle` body `ppfd_series` → store → Rule 3 | `CODE_ONLY_NO_HARDWARE` — optional sensor, disabled by default |
| 13 | **Tank water level sensor** | `config/sensors_registry.json` (`tank_level` optional sensor); `rules/rule4_dynamic.py` (`water_level`; `tank_unit` must be `%`); `api/unified_workflow.py` | `%` (percent full required; non-`%` unit rejected); low-tank default `5%` | optional Rule 4 safety input | `CODE_ONLY_NO_HARDWARE` — optional sensor, disabled by default; stale/missing → fail-closed |
| 14 | **Flow meter** | `config/sensors_registry.json` (`flow_meter` optional sensor); `rules/rule4_dynamic.py` (`actual_flow_ml`) | `mL` (measured volume); truthfulness bound `0 ≤ actual_flow_ml` | optional Rule 4 delivery feedback; tolerance band (default 15%) | `CODE_ONLY_NO_HARDWARE` — optional sensor, disabled by default |
| 15 | **ESP32 telemetry boundary** | `iot/adapters.py` (`DisabledESP32Adapter` = production default; `SimulatedESP32Adapter` = in-memory simulator); `iot/contracts.py` (schema v1.0, max 600 s age, max 30 s clock lead, monotonic sequence, ≤64 sensors) | Telemetry schema v1.0, device_id ≤128 chars, sequence monotonic | Not wired into `/api/v1/cycle` (by design); simulated path only for testing | `DISABLED_DESIGN` — no real transport; simulated adapter is offline-only |

---

## 3. Actuator components

| # | Actor | Where modeled | Contract | Status |
|---|---|---|---|---|
| 16 | **Vent actuator (Rule 3)** | `rules/rule3_dynamic.py` — `_build_action("vent", …)`; `control_enabled=false` by default; `device_not_readable_and_healthy` blocked; `current_device_state_unknown` blocked; `unexpected_device_state` blocked; `elapsed < min_state_change_s` blocked | `executable=false` unless `settings.rule3.control_enabled=true` AND device readable/healthy AND state matches expected AND elapse > min interval | `CODE_ONLY_NO_HARDWARE` — `control_enabled` is NEVER configured true; not wired to any device |
| 17 | **Pump actuator (Rule 4)** | `rules/rule4_dynamic.py` — `pump_on=False` ALWAYS; `requires_external_safety_interlocks=true` ALWAYS; water-level / flow / state validation before dose | Dose capped by `min(dose_ml, daily_left, cycle_left)`; `max_run_s` hard cap; flow tolerance check; wait-time gating | `CODE_ONLY_NO_HARDWARE` — advisory-only; `simulation` mode is software-only with strict double opt-in; no hardware wiring |
| 18 | **Fan / exhaust actuator (Rule 3)** | `rules/rule3_dynamic.py` — alternative to vent when `fan_mode == "exhaust"` | Same gating as vent | `CODE_ONLY_NO_HARDWARE` — same as vent |

---

## 4. Unit-mismatch and validation hazards

| # | Hazard | Detection | Enforcement |
|---|---|---|---|
| 1 | PPFD vs lux vs irradiance | `ppfd_series` vs `Iglob` (W/m²) vs `lux_series` | Mutually exclusive; `Iglob` is `not_interchangeable_with_lux_or_ppfd`; `lux_series` requires `light_conversion.py` spectrum-specific estimate |
| 2 | Outdoor units (Tair/Tout) | `unit_status: must_be_verified_before_provider_activation` | `weather_api` provider disabled until units verified (`config/feature_mapping.json` policy) |
| 3 | Moisture units | `soil_moisture` unit must be `%VWC` (Rule 4: `unit != "%VWC"` → blocked) | `VWC_UNITS` in `rules/rule4_dynamic.py`; pure-`%` / `%VWC` never comparable |
| 4 | Tank unit | `tank_unit` must be `%` (Rule 4); non-`%` → `blocked_sensor` | `_tank_state(water_level, now, max_age_s, tank_unit)` |
| 5 | Stray future timestamps | every rule validates `age > -5s` (Rule 1) / rejects future (`> reject_future_seconds`, buffer) | `ReadingIntervalRestarted` / `ValueError` → 202 ack or 422 |
| 6 | Out-of-range sensor values | `check_reading(..., lo, hi)` (PPFD 0–3000; Rule 4 flow/state; Rule 1 per-field) | fail closed (status `insufficient_data` or `blocked_sensor`) |

---

## 5. What is NOT claimed

- NO hardware is connected or commissioned in this environment.
- NO actuator (vent, pump, fan, ESP32) has been energized or is claimed functional.
- NO live sensor path has been exercised with a real device in this environment (no ESP32, no Modbus, no physical sensor).
- NO external specification (datasheet, register map, or datasheet range) has been verified — units/ranges are claimed only over the code contract as documented in `docs/M3/M3_B_DEPENDENCIES_AND_LIMITATIONS.md` and the code.
- Open-field Rule 4 is NOT wired into the unified workflow (M3-B does not wire it).
- Open-field monitoring does NOT execute Rule 3 — Rule 3 is greenhouse-only.
- Rule 4 remains independent of climate-model/Rule 3 execution.

---

## 6. Mapping to owner-supplied list

The owner's exact 13-item list is not in the repository. This audit covers every hardware surface the repository models (rows 1–18 above): indoor (Tair, Rhair, CO2air, VentLee, Ventwind), outdoor (Tout, Rhout, Windsp, Rain, Iglob), soil (Moisture/Temp/EC/pH ZTS-3002), PPFD, tank level, flow meter, ESP32 boundary, and actuators (vent, fan, pump).

Where the owner needs a different or narrower mapping, the correct path is to supply the exact list; do NOT rename or remove rows to match a count.
