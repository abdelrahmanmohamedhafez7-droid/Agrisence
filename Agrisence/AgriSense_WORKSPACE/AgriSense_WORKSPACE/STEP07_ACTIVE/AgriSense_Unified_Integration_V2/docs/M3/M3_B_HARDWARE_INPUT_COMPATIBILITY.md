# M3-B — Hardware Input Compatibility Audit

**Branch:** `arena/m3-b-ai-integration`
**Date:** 2026-11-22 (UTC)
**Status:** audit only — **no hardware is connected or commissioned**. No actuator is energized. No device is claimed functional.

> **Owner inventory reference:** `docs/M3/OWNER_HARDWARE_INVENTORY_V1.json` (v1.0.0, 13 components, authoritative owner-supplied inventory). The exact 13 devices are recorded there; this document maps each to the repository's logical hardware surfaces.

---

## 1. Owner-supplied physical inventory (13 components) → logical repository surfaces

The repository models the following logical hardware surfaces. Some physical components provide multiple measurements; some logical measurements have no available physical source today. Rows are NOT forced one-to-one.

| HW-ID | Physical component (owner) | Measurement(s) provided by the owner device | Logical repository surface(s) | What is NOT provided |
|---|---|---|---|---|
| HW-611 | BME280 (I2C/SPI) | air temp (°C), relative humidity (%RH), pressure (hPa) | `Tair`/`Tout` (temperature), `Rhair`/`Rhout` (RH); `CO2air` is NOT supplied | One device — not simultaneous indoor+outdoor; pressure not in model contract |
| HW-612 | YF-S401 water flow sensor (0.3–6 L/min) | pulse output for flow-rate | `actual_flow_ml` (Rule 4 delivery feedback) | Calibrated volume conversion; actual pump compatibility |
| HW-613 | Tank pool float switch | discrete level (on/off) | `water_level` (Rule 4 low-tank safety) | Continuous tank percentage — NEVER fabricate 0%/100% from a float switch |
| HW-614 | MQ-135 air quality sensor | raw gas-channel signal | `CO2air` is NOT interchangeable with MQ-135 — NO direct ppm | CO2-specific measurement; the MQ-135 is cross-sensitive; raw voltage/ADC units MUST NOT be treated as CO2 ppm |
| HW-615 | ZTS-3002-TR-ECTHNPKPH-N01 (7-in-1, RS485, IP68) | soil moisture, soil temp, EC, pH, NPK, salinity, TDS (RS485) | `soil_moisture`, `soil_temperature`, `ec`, `ph`, `nitrogen`, `phosphorus`, `potassium`, `salinity`, `tds` (Rule 1) | Exact register map, measurement methods, and NPK independence UNVERIFIED pending exact matching manual; not independent nutrient measurements by default |
| HW-616 | GY-302 BH1750 (I2C) | lux | `ppfd_series`? NO — not interchangeable; `Iglob`? NO — not interchangeable | NO dedicated PPFD/PAR sensor; lux must not be used directly as PPFD/DLI/Iglob; the existing daylight lux→PPFD estimate is estimated and uncalibrated |
| HW-617 | R385 6–12V mini aquarium pump | water delivery | `pump_on` (Rule 4) | Electrical verification, pump-on state, flow compatibility — all future |
| HW-618 | RS485-TTL converter (3.3V) | RS485 communication bridge | Transport for ZTS-3002 (HW-615) | No RS485 protocol, level translation, isolation or load verification |
| HW-619 | 1-ch 5V JQC3F-05VDC-C active-low relay | switched output | `vent` (Rule 3) / `pump` (Rule 4) actuation path | Electrical verification, interlocks — all future |
| HW-620 | ESP32-WROOM-32 DevKit V1 (38-pin) | controller | `iot/adapters.py` disabled/simulated ESP32 boundary | Commissioned transport, WiFi/BLE/ADC — all future |
| HW-621 | 12V 5A 60W slim metal switching supply | 12V DC source | (reference: supplies all 3.3V/5V rails and actuator staging) | Electrical, isolation, ripple — all future |
| HW-622 | XL4015 buck converter (5A adjustable) | Adjustable buck output | 3.3V/5V rail derivation | Electrical, isolation, thermal — all future |
| HW-623 | SG90 micro servo | commanded position | `vent` actuation path (Rule 3) | A commanded angle is NOT verified window position; NO independent window-position feedback; must not fabricate both VentLee and Ventwind model inputs |

### 1.1 Measurements without a physical source today

| Logical surface | Status | Notes |
|---|---|---|
| `VentLee` / `Ventwind` (vent state model inputs) | NO physical source | A single servo cannot fabricate both; NO independent window-position feedback exists |
| `Windsp` (outdoor wind speed) | NO physical source | No wind-speed sensor in the inventory; undocumented unit |
| `Rain` (outdoor rainfall) | NO physical source | No rain-gauge sensor in the inventory; undocumented encoding |
| `Iglob` (outdoor global irradiance) | NO physical source | BH1750 lux is NOT global irradiance; NO dedicated PPFD sensor in the inventory |
| `CO2air` (indoor CO2) | NO physical source | MQ-135 is cross-sensitive and is NOT a CO2 ppm source |
| `Tout`, `Rhout` (outdoor temperature/RH) | NO physical source today | BME280 provides ONE device — not simultaneous indoor+outdoor |

### 1.2 Physical components without logical surfaces today

| HW-ID | Why no logical surface is wired |
|---|---|
| HW-621, HW-622 (power supply, buck converter) | Supply-side only — no data flows into the backend today |
| HW-618 (RS485 converter) | RS485 transport not commissioned; ZTS-3002 not wired |
| HW-619 (relay) | Relay logic not commissioned; not wired into Rule 3/Rule 4 paths |
| HW-620 (ESP32) | ESP32 adapter boundary deliberately disabled (`iot/adapters.py`) |
| HW-623 (SG90 servo) | Vent actuation not implemented — M3-E scope |
| HW-621/HW-622/HW-620 | Supply chain depends on hardware commissioning (M4) |

---

## 2. Verification categories (used in §3+)

| Category | Meaning |
|---|---|
| `CODE_ONLY_NO_HARDWARE` | Code models the input path; no physical device is connected or commissioned. |
| `SYNTHETIC_INPUT_PATH` | The code path is exercised with synthetic/test inputs; not with a live sensor. |
| `DISABLED_DESIGN` | Hardware boundary deliberately disabled (production default). |
| `UNVERIFIED_SPEC` | No machine-readable specification or datasheet is in the repo; compatibility is claimed only over the code contract. |

---

## 3. Sensor components → logical surfaces (preserved architectural evidence)

| # | Logical component | Where modeled | Contract / unit / range | Data path | Status |
|---|---|---|---|---|---|
| 1 | **Indoor temperature (Tair)** | `config/feature_mapping.json` (`legacy_indoor_payload`); `config/settings.py` | `°C`, expected training unit; envelope `Tair ∈ [-50, 60] °C` | `POST /api/v1/readings` → merge → buffer → climate pipeline | `CODE_ONLY_NO_HARDWARE` |
| 2 | **Indoor relative humidity (Rhair)** | same as Tair | `%RH`, expected training unit; envelope `0–100 %RH` | same | `CODE_ONLY_NO_HARDWARE` |
| 3 | **Indoor CO2 (CO2air)** | `legacy_indoor_payload` | `ppm`, expected training unit | same | `CODE_ONLY_NO_HARDWARE` — NO dedicated CO2 source in inventory |
| 4 | **Indoor vent-state indicators (VentLee, Ventwind)** | `legacy_indoor_payload` | `unit_status: training_unit_not_documented` | same | `UNVERIFIED_SPEC` — unit undocumented; no physical source |
| 5 | **Outdoor temperature (Tout)** | `client_external_payload` / `weather_api` | `°C`; `expected_training_unit` | `POST /api/v1/readings` external block → merged sensor data | `CODE_ONLY_NO_HARDWARE` |
| 6 | **Outdoor RH (Rhout)** | same as Tout | `%RH`; expected training unit | same | `CODE_ONLY_NO_HARDWARE` |
| 7 | **Outdoor wind speed (Windsp)** | `client_external_payload` / `weather_api` | `unit_status: training_unit_not_documented` | same | `UNVERIFIED_SPEC` — no physical source |
| 8 | **Rain (Rain)** | `client_external_payload` / `weather_api` | `training_encoding_not_documented` | same | `UNVERIFIED_SPEC` — no physical source |
| 9 | **Global irradiance (Iglob)** | `client_external_payload` / `weather_api` | `W/m²`; not interchangeable with lux or PPFD | same | `CODE_ONLY_NO_HARDWARE` — BH1750 lux NOT acceptable substitute |
| 10 | **Soil moisture/temp/EC/pH/NPK — ZTS-3002** | `rules/rule1_soil_analysis.py` (`raw_registers` 0x0000–0x0008) | per Rule 1 ranges; NPK `mg/kg` is EC-derived placeholder by default | optional sensor; Rule 1 input | `CODE_ONLY_NO_HARDWARE` — no live Modbus/RS485 transport |
| 11 | **Soil temperature (0x0001)** | same as row 10 | `°C`, sign-extended from 16-bit | same | `CODE_ONLY_NO_HARDWARE` |
| 12 | **Light sensor — PPFD (µmol/m²/s)** | `rules/rule3_dynamic.py` (`ppfd_series`; max_gap_s=900, max_ppfd=3000, expected=86400) | `µmol/m²/s` | `POST /api/v1/cycle` body `ppfd_series` → store → Rule 3 | `CODE_ONLY_NO_HARDWARE` — NO dedicated PPFD sensor in inventory |
| 13 | **Tank water level** | `config/sensors_registry.json` (`tank_level` optional); `rules/rule4_dynamic.py` (`water_level`; `tank_unit` must be `%`) | `%` (percent full required; non-`%` unit rejected); low-tank default `5%` | optional Rule 4 safety input | `CODE_ONLY_NO_HARDWARE` — NO continuous % source in inventory; float switches cannot satisfy this |
| 14 | **Flow meter** | `config/sensors_registry.json` (`flow_meter` optional); `rules/rule4_dynamic.py` (`actual_flow_ml`) | `mL` | optional Rule 4 delivery feedback | `CODE_ONLY_NO_HARDWARE` — NO verified volume conversion |
| 15 | **ESP32 telemetry boundary** | `iot/adapters.py` (`DisabledESP32Adapter` production default; `SimulatedESP32Adapter` testing); `iot/contracts.py` (schema v1.0, ≤64 sensors, 600 s age, 30 s clock lead, monotonic sequence) | versioned envelope | Not wired into `/api/v1/cycle` (by design) | `DISABLED_DESIGN` |

---

## 4. Actuator logical surfaces

| # | Logical component | Where modeled | Contract | Status |
|---|---|---|---|---|
| 16 | **Vent actuator (Rule 3)** | `rules/rule3_dynamic.py` — `_build_action("vent", …)`; `control_enabled=false` by default | `executable=false` unless `settings.rule3.control_enabled=true` AND device readable/healthy AND state matches AND elapsed > min interval | `CODE_ONLY_NO_HARDWARE` |
| 17 | **Pump actuator (Rule 4)** | `rules/rule4_dynamic.py` — `pump_on=False` ALWAYS; `requires_external_safety_interlocks=true` ALWAYS | `pump_on=False` always; dose capped by limits; `max_run_s` hard cap | `CODE_ONLY_NO_HARDWARE` |
| 18 | **Fan / exhaust actuator (Rule 3)** | `rules/rule3_dynamic.py` — alternative to vent when `fan_mode == "exhaust"` | same gating | `CODE_ONLY_NO_HARDWARE` |

---

## 5. Unit-mismatch and validation hazards

| # | Hazard | Detection | Enforcement |
|---|---|---|---|
| 1 | PPFD vs lux vs irradiance | `ppfd_series` vs `Iglob` (W/m²) vs `lux_series` | Mutually exclusive; `Iglob` `not_interchangeable_with_lux_or_ppfd`; `lux_series` requires `light_conversion.py` spectrum-specific estimate |
| 2 | Outdoor units (Tout/Rhout) | `unit_status: must_be_verified_before_provider_activation` | `weather_api` provider disabled until units are verified |
| 3 | Moisture units | `soil_moisture` unit must be `%VWC` (Rule 4); `VWC_UNITS` | `_tank_state`/`VWC_UNITS` in Rule 4; never cross units |
| 4 | Tank unit | `tank_unit` must be `%` (Rule 4); non-`%` → `blocked_sensor` | `_tank_state(water_level, now, max_age_s, tank_unit)` |
| 5 | Stray future timestamps | every rule validates `age > -5s`; buffer rejects future timestamps | `ReadingIntervalRestarted` / `ValueError` → 202 ack or 422 |
| 6 | Out-of-range sensor values | `check_reading(..., lo, hi)` (PPFD 0–3000; Rule 4 flow/state; Rule 1 per-field) | fail closed (status `insufficient_data` or `blocked_sensor`) |
| 7 | **Canonical unit validation** (corrected this session) | Feature envelope unit vs canonical mapping unit (`sources[].unit`) enforced in BOTH the generic features path (`sensors_manager.py`) and the API-provider merge path (`data_merger.py`) | generic `features` path and provider merge path both reject unit mismatches; legacy scalar payloads preserved |

---

## 6. What is NOT claimed

- NO hardware is connected or commissioned in this environment.
- NO actuator (vent, pump, fan, servo, ESP32) has been energized or is claimed functional.
- NO live sensor path has been exercised with a real device in this environment.
- NO external specification (datasheet, register map, or datasheet range) has been verified — units/ranges are claimed only over the code contract.
- Open-field Rule 4 remains unlocked (M3-B does not wire it).
- Open-field monitoring does NOT execute Rule 3 — Rule 3 is greenhouse-only.
- Rule 4 remains independent of climate-model/Rule 3 execution.

---

## 7. Mapping of deferred requirements to future milestones

| Deferred requirement | Milestone |
|---|---|
| Calibration, electrical verification, communication protocol verification, isolation and safety interlock sign-off | M4 |
| Open-field enclosures, weatherproofing, mounting for soil/light sensors | M3-D |
| Dedicated PPFD/PAR sensor integration | M3-C |
| Dedicated CO2 sensor | M4 |
| Independent window-position feedback | M3-E |
| Indoor/outdoor sensor placement | M3-D |
| Rule 4 continuous tank-percentage feedback / flow volume calibration | M3-D |
| Rule 3 vent actuation + safety interlocks | M3-E |
