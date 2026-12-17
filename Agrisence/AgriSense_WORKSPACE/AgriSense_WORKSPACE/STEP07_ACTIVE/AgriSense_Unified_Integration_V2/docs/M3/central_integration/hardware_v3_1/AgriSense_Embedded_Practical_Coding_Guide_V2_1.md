# AgriSense Embedded — Practical Coding Guide

**Version:** 2.1 — 17 December 2026 (owner-confirmed inventory revision)  
**Audience:** Embedded team (ESP32-WROOM-32 main node and ESP32-CAM OV3660 camera node)  
**Purpose:** An implementation-oriented companion to P4 v0.1.0, not a replacement for its contracts or a final firmware release.

> **Scope:** The owner-provided component list dated 17 December 2026 is the sole current procurement/implementation scope. See the companion `AgriSense_Owner_Hardware_Catalog_V3_1.json`. This includes exactly two tank float switches (one installed at the lower level and one at the upper level, positions owner-specified but as-built verification pending), the OV3660 camera, four LED colours and three LM2596 adjustable buck converters. No additional component is assumed or requested. Exact part revisions, wiring, quantities not expressly stated, pins, registers, calibration, electrical limits and physical commissioning remain unverified. All actuator examples remain mock-only. P4 wire and safety contracts remain controlling; new hardware is not an authorization to actuate.

## 1. What to implement, in what order

| Chapter | Existing component / task | Scope |
|---|---|---|
| 2 | ESP32-WROOM-32 main node | Board setup, scheduler, health and acquisition |
| 3 | BME280 | Temperature, humidity, pressure |
| 4 | ZTS-3002 7-in-1 + RS485-TTL | Soil readings from reviewed register map |
| 5 | BH1750 | Illuminance in lux |
| 6 | MQ-135 | Raw ADC gas response |
| 7 | YF-S401 | Pulse count and calibrated flow/volume |
| 8 | 12V pump (model unconfirmed) + 5V relay | Mock command execution and local supervision |
| 9 | Two SG90 servos | Independent Window A/B state machines, mock only |
| 10 | 12V 5A PSU and LM2596 ×3 | Configuration and evidence, no firmware driver |
| 11 | ESP32-CAM + OV3660 | Owner-confirmed; separate camera target |
| 12 | Red, green, yellow, white LEDs / buzzer | Three status colours; white camera illumination at night |
| 13 | MQTT/TLS, JSON, time, identity | P4 contract integration; offline first |
| 14 | Integration tests and handover | Two independent projects |
| 15 | Float switches: low/high ×2 | One lower and one upper tank switch; discrete observations and local safety |
| 16 | Hardware catalog and backend reconciliation | Explicit differences and integration gates |

Excluded from implementation scope: additional CO2 sensors, extra BME280, PAR/radiation sensors, position/limit switches and all hardware outside the owner list. Missing feedback or required protection is a limitation, not a value to simulate in physical mode.

### 1.1 Architecture and responsibilities

```mermaid
flowchart TD
  S[Main node sensors] --> D[Validated local measurements]
  D --> T[Telemetry adapter]
  T --> B[Backend: R1-R5, models, durable workers]
  B --> C[Authorized scoped command]
  C --> V[ESP32 local admission and safety supervisor]
  V --> M[Mock HAL during development]
  M --> R[ACK / result claims]
  R --> B
  CAM[ESP32-CAM OV3660] --> U[Capture / protected upload adapter]
  U --> B
```

Backend owns agricultural decisions (R3 ventilation, R4 irrigation, crop and disease rules). Firmware owns measured data, command validation, local protection and truthful execution reports. Never implement a second R3 based on arbitrary temperature/humidity thresholds. Manual control is a mode/request subject to the same authorization and local safety checks; it is not an override. GUI and Flutter use the same backend. A command/ACK/PWM request does not establish actual movement, water delivery, or physical safety.

### 1.2 Suggested source layout

```text
main_node/
  src/main.cpp
  include/board_config.hpp
  include/measurement.hpp
  src/drivers/bme280_driver.cpp
  src/drivers/soil_rs485.cpp
  src/drivers/bh1750_driver.cpp
  src/drivers/mq135_driver.cpp
  src/drivers/flow_counter.cpp
  src/drivers/tank_switches.cpp
  src/control/pump.cpp
  src/control/windows.cpp
  src/control/local_safety.cpp
  src/protocol/telemetry.cpp
  src/protocol/command.cpp
  src/protocol/transport.cpp
  tests/
camera_node/                 # independent OV3660 camera target
  src/main.cpp
  src/capture.cpp
  src/upload.cpp
  src/protocol.cpp
  tests/
shared/                      # stateless utilities only
  measurement.hpp
  clock.hpp
  contract_adapter.hpp
```

This is a suggested layout, not an existing repo path. Keep each node's configuration, credentials, boot/session identifiers, queue and journal independent. Choose and pin the team's existing framework (Arduino-ESP32 or ESP-IDF) and library versions in its build metadata. The library suggestions below are candidates, not qualified dependencies. No framework version or actual pin map was supplied to this guide. Use the P4 target-conformance tests before claiming compatibility.

### 1.3 Common data interface (C++17 host skeleton)

This internal interface is intentionally **not** the wire schema. Map through the reviewed F01 adapter, not by directly serializing it. No invalid reading becomes a valid zero. Unknown/unavailable values remain absent internally; F01 telemetry requires numeric values, so the adapter must use the approved missing-data/health mechanism rather than emit null/NaN or invent an enum. A previously good value must not be relabeled fresh.

```cpp
#include <cmath>
#include <cstdint>
#include <optional>
#include <string>

enum class Quality { Valid, Unavailable, Invalid, Stale, Uncalibrated };
struct Sample {
    std::optional<double> value;
    Quality quality;
    std::string quantity;    // internal semantic name, not a wire channel ID
    std::string unit;        // internal unit; verify registered wire unit
    uint64_t monotonic_ms;
};
Sample checked(double x, bool valid, const char* q, const char* unit,
               uint64_t now) {
    if (!valid || !std::isfinite(x))
        return {std::nullopt, Quality::Invalid, q, unit, now};
    return {x, Quality::Valid, q, unit, now};
}
```

Keep actual UTC observation time separate from monotonic elapsed time. Unknown UTC must not be fabricated. Use immutable acquisition timestamps, documented freshness, sensor status and provenance. The team must supply verified board configuration, sampling policies, calibration and source-backed channel bindings; leave unknown parameters unset and fail closed.

## 2. ESP32-WROOM-32 — main node

**Purpose:** Acquire and validate readings, maintain local health, receive commands and supervise independent actuator resources. Main node does not execute the AI models.

**Library:** Existing Arduino-ESP32 core (`Wire`, `HardwareSerial`, GPIO/ADC APIs) or equivalent ESP-IDF drivers; FreeRTOS/task scheduler only as appropriate to the existing framework. Use approved monotonic clock and durable storage abstraction. Do not hard-code GPIO or sampling periods.

**Inputs / outputs:** Reviewed board config, sensor readings, authorized command bytes, clock and local safety state → typed measurements, heartbeat, protocol claims and mock actuator requests.

**Functions:** `loadConfig()`, `initSensors()`, `tickSafety()`, `pollTransport()`, `sampleDueSensors()`, `flushBoundedQueue()`, `reportHealth()`.

**Logic:** Verify board profile → start in inhibited state with physical outputs disconnected → initialize each driver independently → poll safety before and during normal work → schedule bounded acquisition/network work → validate data → send via reviewed transport adapter. A failed optional sensor must not block unrelated acquisition. Safety-critical missing data inhibits affected operations.

```mermaid
flowchart TD
 A[Boot / outputs inhibited] --> B{Config verified?}
 B -- No --> C[Report configuration failure; remain inhibited]
 B -- Yes --> D[Initialize independent drivers]
 D --> E[Safety supervision]
 E --> F[Bounded polling and acquisition]
 F --> G[Validate and queue observations]
 G --> E
```

**Pseudocode:** `while running: safety.tick(); transport.pollBounded(); sensors.pollDue(); queue.flushBounded(); health.tick();` Keep callbacks short; do not wait for network in a protection path.

**Code skeleton** (framework adapter methods must be implemented by the team):

```cpp
struct MainRuntime {
    bool configured = false;
    void setup() {
        inhibitAllOutputs();             // MOCK / outputs disconnected
        configured = loadVerifiedConfig();
        if (configured) initSensors();
    }
    void loop() {
        tickSafety();                    // never skipped by network failure
        if (!configured) { reportConfigFault(); return; }
        pollTransportBounded();
        sampleDueSensors();
        flushBoundedQueue();
        reportHealth();
    }
    void inhibitAllOutputs(); bool loadVerifiedConfig(); void initSensors();
    void tickSafety(); void reportConfigFault(); void pollTransportBounded();
    void sampleDueSensors(); void flushBoundedQueue(); void reportHealth();
};
```

**Errors:** Invalid config, failed sensor initialization, watchdog/reset, storage or time failure → explicit degraded/inhibited state; no automatic actuator resume after reset. Do not hide errors behind a single healthy flag.

**Tests:** Missing configuration inhibits commands; one driver fails while unrelated reads continue; network stall does not prevent safety tick; reset with unresolved command retains uncertainty; bounded queue full does not drop protection obligations.

**Backend mapping:** Main node owns telemetry and heartbeat; backend owns enrollment, bindings, scope and command issuance. See chapter 13.

## 3. BME280 — temperature, humidity and pressure

**Purpose:** Indoor environmental observation. One BME280 cannot represent simultaneous indoor and outdoor measurements. Pressure is not a current climate-model feature.

**Library:** Candidate Arduino `Adafruit BME280` with `Wire` (or team's existing verified equivalent); ESP-IDF I2C adapter if applicable. Verify that the actual module is BME280, bus/address and library return units. No guessed I2C address.

**Inputs / outputs:** Reviewed I2C settings, acquisition time → temperature °C, relative humidity %, pressure Pa (or reviewed hPa conversion). No guessed external temperature.

**Functions:** `beginClimate()`, `readClimate()`, `validateClimate()`, `publishClimate()`.

**Logic:** Initialize using actual module address → read three quantities → check finite values and RH 0–100% → retain observation time and quality → map each independent channel. Other plausibility ranges come from the actual datasheet and approved profile.

```mermaid
flowchart TD
 A[Read BME280] --> B{Init / read OK?}
 B -- No --> C[Unavailable]
 B -- Yes --> D{Finite and RH in range?}
 D -- No --> E[Invalid]
 D -- Yes --> F[Timestamp and queue each valid quantity]
```

**Pseudocode:** `if device ready: read temp, RH, pressure; validate individually; publish valid samples; else record unavailable.`

**Code skeleton** (host logic; hardware adapter wraps `readTemperature`, `readHumidity`, `readPressure` if that library is selected):

```cpp
struct ClimateRaw { double temp_c, rh_pct, pressure_pa; bool read_ok; };
struct ClimateSamples { Sample temp, rh, pressure; };
ClimateSamples climateSamples(const ClimateRaw& r, uint64_t t) {
    return {
        checked(r.temp_c, r.read_ok, "temperature", "degC", t),
        checked(r.rh_pct, r.read_ok && r.rh_pct >= 0 && r.rh_pct <= 100,
                "relative_humidity", "%", t),
        checked(r.pressure_pa, r.read_ok && r.pressure_pa > 0,
                "pressure", "Pa", t)
    };
}
// Pa / 100 = hPa only when the registered channel requires hPa.
```

**Errors:** I2C timeout, wrong module, NaN, invalid RH, stale sample → no fresh replacement value. Report status, retry within reviewed bounded policy.

**Tests:** Valid reading; RH=0/100 boundaries; out-of-range RH; NaN; failed init/read; stale input; pressure conversion and independent failures.

**Backend mapping:** Indoor T/RH may supply compatible `Tair`/`Rhair` only via approved binding and cadence; no `Tout`/`Rhout` duplication, and pressure is not silently supplied to the climate feature vector. R3 and climate inference stay in the backend.

## 4. ZTS-3002 7-in-1 soil sensor and RS485-TTL converter

**Purpose:** Read soil moisture, temperature, EC, pH and device-reported N/P/K from the existing soil probe. The converter is the transport interface, not a sensor.

**Library:** Existing UART/RS485 driver and a Modbus RTU library only if the actual sensor manual confirms that protocol (e.g. candidate `ModbusMaster` in an Arduino project). Verify slave ID, baud, parity, stop bits, function code, register address/count, signedness, scaling, word order, direction control and timeout. No assumptions based on similar sensors.

**Inputs / outputs:** Actual reviewed manual/register map and complete verified frame → individual measured channels with native/approved units and provenance. NPK is device-reported; not a substitute for lab-validated nutrient availability.

**Functions:** `initSoilBus()`, `requestRegister()`, `verifyResponse()`, `decodeRegister()`, `collectSoil()`, `reportSoilFault()`.

**Logic:** Check configuration → bounded request → validate response address/function/length/CRC/exception → decode using exact register spec → apply approved scale and offset → validate and report individual channels. No all-zero fallback when communications fail.

```mermaid
flowchart TD
 A[Verified register map] --> B[Read bounded RS485 transaction]
 B --> C{Valid response?}
 C -- No --> D[Fault / unavailable]
 C -- Yes --> E[Decode using manual]
 E --> F{Approved scaling and unit?}
 F -- No --> D
 F -- Yes --> G[Report independent readings]
```

**Pseudocode:** `for each verified register group: response = read(); if CRC/function/address/count invalid: mark unavailable; else decode using map; validate native value; preserve raw evidence.`

**Code skeleton:** a decode boundary; `decodeRaw` and `readVerifiedFrame` are team driver functions, not made-up register maps.

```cpp
struct SoilRegister {
    uint16_t address;
    uint16_t word_count;
    double scale, offset;
    bool verified;
    const char* quantity;
    const char* unit;
};
Sample soilReading(const SoilRegister& spec, std::optional<double> raw,
                   uint64_t now) {
    if (!spec.verified || !raw)
        return {std::nullopt, Quality::Unavailable,
                spec.quantity, spec.unit, now};
    return checked(*raw * spec.scale + spec.offset,
                   std::isfinite(spec.scale) && std::isfinite(spec.offset),
                   spec.quantity, spec.unit, now);
}
// Populate actual address/word_count/scale/offset ONLY from the verified manual.
```

**Errors:** Timeout, CRC, exception response, wrong slave, incomplete frame, unsupported register, invalid units → refuse affected data; bounded retry; report status. Do not publish partial garbage as valid.

**Tests:** Manual-backed known frame; invalid CRC; exception response; timeout; swapped words/signedness; unknown register map; scale mismatch; independent valid channels despite a failed one.

**Backend mapping:** Soil moisture/temperature/EC/pH/device-reported NPK feed compatible R1/R2 and irrigation inputs where applicable. EC conversion µS/cm ÷ 1000 = dS/m only if the source unit is established. No invented soil texture, depth or lab-equivalent NPK.

## 5. BH1750 — light sensor

**Purpose:** Report illuminance in lux. It does not directly measure solar irradiance W/m², PPFD or DLI.

**Library:** Candidate Arduino `BH1750` library with `Wire`, or existing I2C driver. Verify actual address, mode, integration time and error return behavior.

**Inputs / outputs:** Completed measurement from actual sensor → lux, timestamp and quality.

**Functions:** `beginLight()`, `startLightRead()`, `readLight()`, `validateLux()`.

**Logic:** Initialize reviewed mode → wait nonblocking for measurement readiness → read lux → validate finite/nonnegative and profile limits → publish. Do not interpret a failed read as darkness.

```mermaid
flowchart LR
 A[Start / poll light read] --> B{Ready and valid?}
 B -- Yes --> C[Lux sample]
 B -- No --> D[Not ready / unavailable]
```

**Pseudocode:** `if measurementReady: read lux; if status OK and finite nonnegative: publish lux; else mark error.`

**Code skeleton:**

```cpp
Sample lightSample(double lux, bool read_ok, uint64_t now) {
    return checked(lux, read_ok && lux >= 0, "illuminance", "lux", now);
}
```

**Errors:** Bus error, negative library error return, saturation or invalid profile → record quality, no fabricated zero or scientific conversion.

**Tests:** Zero lux valid when truly measured; valid positive reading; negative error code; NaN; not-ready; missing device; no automatic lux-to-Iglob conversion.

**Backend mapping:** Registered light/illuminance observation only. Model `Iglob` remains unavailable unless a separate approved, validated source exists; no new hardware is proposed here.

## 6. MQ-135 — raw gas response

**Purpose:** Provide a raw air-quality/gas-response observation. It is cross-sensitive and does not provide verified CO2 ppm without an approved measurement method.

**Library:** Existing ADC driver (`analogRead` candidate for Arduino-ESP32). Actual ADC pin, input voltage, attenuation, ADC/Wi-Fi compatibility, conditioning and sensor warmup must be reviewed. Do not apply an assumed voltage or calibration curve.

**Inputs / outputs:** Actual ADC samples and approved hardware/readiness settings → raw count and, only if calibrated, approved voltage/derived measurement; no default ppm.

**Functions:** `initGasAdc()`, `pollWarmup()`, `sampleRawGas()`, `validateRawGas()`.

**Logic:** Confirm electrical review and actual ADC config → mark unavailable until readiness → bounded sampling → check range using actual ADC configuration → report raw count and provenance. Do not use raw ADC thresholds as agronomic control decisions.

```mermaid
flowchart TD
 A[ADC and readiness checks] --> B{Ready?}
 B -- No --> C[Unavailable]
 B -- Yes --> D[Read raw count]
 D --> E{In verified ADC range?}
 E -- Yes --> F[Raw measurement]
 E -- No --> G[Invalid]
```

**Pseudocode:** `if config and readiness verified: read raw; validate against configured ADC range; report raw; else unavailable.`

**Code skeleton:**

```cpp
Sample gasSample(int raw, int adc_max, bool configured, bool ready,
                 uint64_t now) {
    if (!configured || !ready || adc_max <= 0)
        return {std::nullopt, Quality::Unavailable, "gas_raw", "count", now};
    return checked(raw, raw >= 0 && raw <= adc_max, "gas_raw", "count", now);
}
```

**Errors:** Warmup not complete, input saturation, electrical uncertainty, invalid range, ADC error → explicit unavailable/degraded state; no ppm estimates.

**Tests:** Ready valid count; not ready; missing calibration/config; negative/overrange; saturation handling by approved policy; prove raw value never maps to `CO2air` automatically.

**Backend mapping:** Raw gas-response diagnostic only. `CO2air` is unavailable if no approved CO2 source exists. No Rule3 duplicate inside firmware.

## 7. YF-S401 — water flow pulse measurement

**Purpose:** Capture pulse counts and elapsed time. Convert to volume/flow only when the exact installed sensor and operating conditions have a verified pulses-per-litre calibration.

**Library:** Existing ESP32 pulse-counter/interrupt HAL (ESP-IDF PCNT or framework-appropriate interrupt implementation). Counter snapshot must be atomic. Verify signal levels, edge selection, noise, overflow and actual flow range. No guessed K-factor.

**Inputs / outputs:** Coherent pulse delta N, elapsed seconds, calibration K pulses/litre, identity/quality → raw pulse count, and qualified volume mL / flow mL/min where supported.

**Functions:** `initPulseCounter()`, `snapshotCount()`, `computeDelta()`, `convertFlow()`, `reportFlowFault()`.

**Logic:** Acquire atomic counter snapshot with monotonic timestamp → distinguish valid delta from reset/overflow/uncertain interval → retain raw count → if verified calibration and interval, compute volume and average flow → preserve calibration identity and evidence interval. Do not silently reset a counter when an operation starts.

```mermaid
flowchart TD
 A[Atomic count snapshot] --> B{Valid delta and elapsed?}
 B -- No --> C[Unknown interval]
 B -- Yes --> D[Raw pulse delta]
 D --> E{Calibration verified?}
 E -- No --> F[Raw only; volume unavailable]
 E -- Yes --> G[Compute volume / flow]
```

**Pseudocode:** `if coherent delta and dt>0: retain N; if K is approved: volume_ml=1000*N/K; flow_ml_per_min=60000*N/(K*dt); else no volume claim.`

**Code skeleton:**

```cpp
struct FlowValue { double volume_ml, flow_ml_min; };
std::optional<FlowValue> calibratedFlow(uint64_t pulses, double seconds,
                                        double pulses_per_litre,
                                        bool interval_ok, bool calibrated) {
    if (!interval_ok || !calibrated || !std::isfinite(seconds) ||
        !std::isfinite(pulses_per_litre) || seconds <= 0 || pulses_per_litre <= 0)
        return std::nullopt;
    const double ml = 1000.0 * static_cast<double>(pulses) / pulses_per_litre;
    const double rate = 60.0 * ml / seconds;
    if (!std::isfinite(ml) || !std::isfinite(rate)) return std::nullopt;
    return FlowValue{ml, rate};
}
```

**Errors:** Uncertain reset, counter wrap not reconciled, missing calibration, invalid duration, disconnected/noisy sensor → unavailable; zero pulses is not proof of a safe tank or a functioning sensor. No fixed no-flow timeout is assigned by this guide.

**Tests:** Known synthetic pulse count; zero valid pulse delta; zero duration; no calibration; reset/overflow; concurrent pulse snapshot; operation interval correlation. Example for host test ONLY: 100 pulses, K=1000, 10 s → 100 mL and 600 mL/min; this is not a hardware calibration.

**Backend mapping:** Raw pulse diagnostic; calibrated operation-water evidence is separate from pump state. P4 `operation_evidence` requires operation ID/version, resource, observation and approved calibrated evidence/provenance. Do not claim water volume from a relay state or elapsed pump command alone. Final SC04 integration must be confirmed by General Central.

## 8. 12V pump (exact model unconfirmed) and 5V relay — mock-only control

**Purpose:** Implement command handling and local protection independently of Rule4. The relay controls the pump path only. Actual relay polarity, power/load and electrical suitability are not assumed.

**Library:** Existing GPIO HAL for future reviewed implementation; host mock HAL now. No physical GPIO writes in this chapter.

**Inputs / outputs:** Reviewed command intent, trusted expiry, resource identity, durable command state, independent local protection checks → mock request and truthful ACK/result. Actual operation time and water volume remain separate.

**Functions:** `admitPumpCommand()`, `reserveDurably()`, `requestMockRun()`, `requestMockStop()`, `tickPumpProtection()`, `reportPumpResult()`.

**Logic:** Verify exact command/version/identity/digest and absolute expiry → require applicable shared gates and local protective eligibility → durable dedup/reservation → retain original deadline/obligation → mock run/stop request → independent supervisor continues during network loss → report result with uncertainty. Unknown outcome cannot authorize another run; a stop request or ACK cannot discharge unresolved physical evidence. Use the two discrete float switches in chapter 15 and independently qualified flow protection. Missing, stale, contradictory, uncommissioned or insufficient-water observations inhibit new runs. If required dry-run protection cannot be proved, real pumping remains inhibited. No invented percentage or bypass.

```mermaid
flowchart TD
 A[Command received] --> B{Authority, expiry, protection valid?}
 B -- No --> C[Reject / inhibit]
 B -- Yes --> D{Durable reservation valid?}
 D -- No --> C
 D -- Yes --> E[MOCK run / stop request]
 E --> F[Independent supervisor]
 F --> G[Report outcome / uncertainty]
```

**Pseudocode:** `if any gate false: deny; if duplicate: return recorded claim; if conflict/unknown: reconcile; reserve before output; mock request; never extend original deadline; continue supervisor.`

**Code skeleton:** The following is deliberately an inert host-test planning function. It does not implement the full P4 state machine and cannot switch a relay.

```cpp
enum class MockIntent { Reject, Run, Stop, Reconcile };
struct PumpGate {
    bool authority, time_valid, scope_valid, safety_eligible;
    bool reservation_ok, unresolved_prior_run, is_run;
};
MockIntent planPumpMock(const PumpGate& g) {
    if (!g.authority || !g.time_valid || !g.scope_valid)
        return MockIntent::Reject;
    if (!g.reservation_ok) return MockIntent::Reconcile;
    if (g.is_run && g.unresolved_prior_run) return MockIntent::Reconcile;
    if (g.is_run && !g.safety_eligible) return MockIntent::Reject;
    // STOP request remains distinct from independent protection/confirmation.
    return g.is_run ? MockIntent::Run : MockIntent::Stop;
}
```

**Errors:** Expired/foreign command, storage failure, unknown prior run, missing safety measurement, disconnect, reset → reject or preserve uncertainty, keep independent protection obligation. Follow P4 safety state machines and approved local safe behavior; do not guess an electrical output state.

**Tests:** Valid synthetic run; invalid/expired command; duplicate no new effect; unknown prior operation; stop failure cannot extend original deadline; local supervision with network unavailable; missing dry-run eligibility rejects run; pump operation result distinct from volume.

**Backend mapping:** F03 `pump_run` → F01 `pump/run` with `authorized_runtime_s` finite positive; `pump_stop` → `pump/stop` with empty parameters. No arbitrary dose/threshold or direct GUI relay switch. Result reports running/stopped claim; only separate qualified evidence can establish delivery.

## 9. SG90 — two independent window servos (mock-only control)

**Purpose:** Handle commands for Window A and Window B separately. Both may receive a backend demand, but each maintains its own identity, state, fault, history and evidence. A commanded PWM angle is not measured window position.

**Library:** Candidate existing servo/PWM abstraction (`ESP32Servo` or ESP-IDF PWM driver) only after toolchain and actual hardware review; host mock now. No guessed angle, pin, travel duration, torque or safe direction.

**Inputs / outputs:** Authorized `window/set_state` intent, exact window resource key, desired state, expiry, local protection and durable reservation → independent mock request and reported outcome. Position remains unknown without qualified evidence.

**Functions:** `initWindowA/B()`, `admitWindowCommand()`, `reserveWindowCommand()`, `requestMockWindow()`, `tickWindowProtection()`, `reportWindowResult()`.

**Logic:** Backend computes R3; firmware selects exact resource A or B → validates command and safety → records command identity and pending state → mock action only → records truthful reported claim and uncertainty. Other window remains unchanged unless independently commanded. Manual and automatic requests use the same admission contract. No local temperature/humidity-based agricultural threshold.

```mermaid
flowchart TD
 A[Authorized window command] --> B{Exact A or B and gates?}
 B -- No --> C[Reject]
 B -- Yes --> D[Reserve that resource only]
 D --> E[Mock movement request]
 E --> F[Reported claim / unknown]
 F --> G[Preserve independent state]
```

**Pseudocode:** `route exact window key; if any authority/expiry/local gate fails deny; persist reservation; request mock state for selected window only; record result as claim; never infer physical position.`

**Code skeleton:**

```cpp
enum class WindowId { A, B };
enum class Desired { Open, Closed };
struct WindowRequest { WindowId id; Desired desired; };
struct WindowGates { bool authority, expiry, local_safe, reservation; };
std::optional<WindowRequest> planWindowMock(WindowId id, Desired d,
                                            const WindowGates& g) {
    if (!g.authority || !g.expiry || !g.local_safe || !g.reservation)
        return std::nullopt;
    return WindowRequest{id, d}; // no PWM, no physical feedback claim
}
```

**Errors:** Wrong window, unknown mechanical/position feedback, expiry, duplicate, reboot, storage failure → refuse or report unknown; do not infer that closing is universally safe. No movement claim from GPIO/PWM success alone. The full P4 mock supervision and recovery tables remain authoritative.

**Tests:** A request leaves B untouched; B failure leaves A history untouched; wrong resource; duplicate/conflicting command; expired command; network loss; restart with unresolved movement; PWM claim is not position confirmation.

**Backend mapping:** Internal F03 `window_state` → wire `window/set_state`; parameters `desired_state` = `open` or `closed`; resource keys `vent_v1:["farm","plot","a"]` or `b` using actual enrolled scope, not these placeholder literal values. Result kind `window_set_state`; reported state, quality, provenance as required by the exact schema. R3 may return unavailable/degraded when climate inputs are incomplete. No direct override from raw sensor thresholds.

## 10. 12V 5A power supply, three LM2596 adjustable buck converters, hose, transistors and resistors

**Purpose:** Document actual power configuration, three converter branches and limitations, plus the hydraulic path and output interface components. Do not reuse XL4015 current or thermal assumptions. Exact transistor types, resistor values, hose dimensions, converter output settings and branch assignments must be reviewed. These accessories do not create additional software sensors.

**Library:** None. No voltage/current monitoring driver is claimed unless already verified hardware supplies that measurement.

**Inputs / outputs:** Team's actual reviewed power schematic, three converter output/peak-load/thermal reviews, hydraulic compatibility, load/logic review, pin map and startup evidence → configuration readiness record; no fabricated power telemetry.

**Functions:** `validateBoardConfig()`, `loadCommissioningStatus()`, `inhibitOutputs()` (mock during development).

**Logic:** Require reviewed actual configuration → keep default inhibit → record readiness only with evidence. Do not encode rated label as measured voltage or current.

```mermaid
flowchart LR
 A[Actual power and board review] --> B{Qualified?}
 B -- No --> C[Outputs inhibited]
 B -- Yes --> D[Record reviewed configuration; await separate operation approval]
```

**Pseudocode:** `if review missing or invalid: configurationReady=false; inhibit affected physical operations.`

**Code skeleton:**

```cpp
bool configurationReady(bool board_map_reviewed, bool power_reviewed,
                        bool applicable_protection_reviewed) {
    return board_map_reviewed && power_reviewed && applicable_protection_reviewed;
}
```

**Errors / tests:** Absent review, changed wiring/config, reset, unavailable evidence → not ready; test each false prerequisite independently. This function is not an electrical safety certificate.

**Backend mapping:** Only approved configuration/health status through reviewed contract; no invented voltage/ampere fields or physical enablement.

## 11. ESP32-CAM + OV3660 — confirmed camera variant

**Purpose:** Independent color JPEG capture and transfer. No plant disease model on the MCU. OV3660 supersedes the historical OV2640 assumption. Exact board revision and supported camera driver configuration must be established by the team; no OV2640-only pin/profile assumptions.

**Library:** Candidate Espressif `esp_camera` driver included/available in the chosen supported framework; reviewed HTTPS client. Actual OV3660 sensor identification, camera board, pin map, PSRAM, driver version, JPEG frame settings and memory budget must be verified. Reject unsupported/mismatched camera configuration. Do not assume the board profile or upload endpoint.

**Inputs / outputs:** Authorized capture request, actual capture identity and reviewed configuration → JPEG bytes and status/transfer metadata, then independently verified durable backend receipt.

**Functions:** `initCamera()`, `validateCaptureRequest()`, `captureJpeg()`, `validateBuffer()`, `queueUpload()`, `releaseBuffer()`, `correlateReceipt()`.

**Logic:** Validate identity/expiry and dedup → capture only when approved environment allows → for an approved night/low-light capture, use the qualified white illumination path (chapter 12), wait for verified exposure readiness and check image quality → validate bounded buffer and JPEG type/length → hash exact bytes → store/retry within reviewed policy without changing capture identity → authorized protected upload → await matching durable receipt → report state. Upload completion is not AI inference completion. Release buffers on every path. In this guide exercise using existing fixture bytes only, no live upload/capture authorization.

```mermaid
flowchart TD
 A[Capture request] --> B{Authority and resource ready?}
 B -- No --> C[Reject / unavailable]
 B -- Yes --> D[Capture adapter or fixture]
 D --> E{Bounded valid JPEG?}
 E -- No --> C
 E -- Yes --> F[Digest and durable queue]
 F --> G[Approved transfer adapter]
 G --> H{Matching durable receipt?}
 H -- No --> I[Pending / failed]
 H -- Yes --> J[Receipt confirmed; inference separate]
```

**Pseudocode:** `validate request; reserve; obtain JPEG; validate size and decode contract; hash exact bytes; queue same identity; release buffer; wait matching receipt; no inference claim.`

**Code skeleton** (only a byte-boundary precheck; not complete JPEG validation):

```cpp
#include <cstddef>
bool jpegPrecheck(const uint8_t* bytes, size_t n) {
    constexpr size_t MAX_JPEG = 15u * 1024u * 1024u;
    return bytes && n >= 4 && n <= MAX_JPEG &&
           bytes[0] == 0xFF && bytes[1] == 0xD8 &&
           bytes[n-2] == 0xFF && bytes[n-1] == 0xD9;
}
// Must ALSO validate actual JPEG format/decode and approved dimension/memory limits.
// 15 MiB is the project wire bound, not a promise that MCU RAM can hold that size.
```

**Errors:** Allocation/capture failure, oversize, bad JPEG, timeout, conflicting bytes, wrong receipt, restart → preserve capture identity and explicit pending/failure; never fabricate diagnosis. Separate camera credentials and queues; cannot send pump/window commands.

**Tests:** Existing valid JPEG fixture; truncated/corrupt; over limit; duplicate same identity; conflicting digest; upload failure; mismatched receipt; release buffer on failure. Physical OV3660 camera qualification remains separate: actual target build, color JPEG decode, capture/upload, focus/lighting, and independent labeled image quality evaluation are required. No inference accuracy inheritance from OV2640.

**Backend mapping:** P4 F01 capture_request/image_receipt down; capture_status/image_upload up are structural metadata. G03 protected HTTPS JPEG admission, durable receipt and actual inference need current accepted endpoint/contract. No invented URL, certificate or header.

## 12. Red, green, yellow, white LEDs and buzzer

**Purpose:** Red, green and yellow preserve existing P4/G04 status meanings; buzzer is a local critical alarm. The owner explicitly assigns the white LED to greenhouse night illumination so the OV3660 camera can capture usable images after dark. It is not a status indicator or grow light. Whether to illuminate continuously during an approved night interval or only around capture is not yet specified; agree on the timing, responsible node, actual pin/driver, electrical and thermal limits and exposure behavior before physical enabling. Do not assume that lighting guarantees image quality or diagnostic accuracy. Exact buzzer and driver type remain unconfirmed.

**Library:** Existing GPIO/timer abstraction, mock indicator adapter; actual pin/polarity and electrical driver reviewed by the team. No guessed active level.

**Inputs / outputs:** Scoped local faults, approved backend indicator intents, verified receipt event, monotonic time → abstract indicator state; approved night/capture lighting context → separate abstract white-light request. No alert engine or new physical output authorization.

**Functions:** `updateIndicatorIntent()`, `tickIndicatorTimer()`, `handleReceiptOnce()`, `handleMute()`, `requestWhiteLight()`, `checkExposureReady()`, `releaseWhiteLight()`.

**Logic:** Fault/unsafe → red; green only when required health/freshness verified; yellow nonblocking two-second intent after matching durable image receipt (not merely capture/upload or inference). Critical buzzer/mute remains separate from incident resolution. Exact precedence and dedup follow current P4/G04 contract; no invented policy. White lighting is separate: require approved timing policy and driver readiness, use it for night illumination, and coordinate capture after exposure readiness. Do not turn yellow on merely because white is on. On lighting failure, timeout or invalid configuration, report lighting/capture degradation; do not claim a usable image. Physical outputs remain disabled until qualified.

```mermaid
flowchart LR
 A[Qualified intent / local fault] --> B[Evaluate approved priority]
 B --> C[Mock indicator state]
 C --> D[Nonblocking timer / health update]
 N[Approved night lighting request] --> W{Lighting configured and qualified?}
 W -- No --> X[Unavailable / no light request]
 W -- Yes --> Y[Mock white illumination request]
 Y --> Z[Check exposure / capture quality]
```

**Pseudocode:** `update local fault priority; apply authorized indicator event; start timer once for matching receipt; tick without delay; mute does not resolve incident; evaluate approved night-light context separately; if qualified, request white illumination and check exposure; otherwise report unavailable.`

**Code skeleton:** Pure timer and white-light mock intent predicates, not GPIO implementations or full priority/scheduling policies.

```cpp
bool yellowIntentActive(bool receipt_verified, uint64_t started_ms,
                        uint64_t now_ms) {
    return receipt_verified && now_ms >= started_ms &&
           now_ms - started_ms < 2000;
}
// Approved policy decides the request window; no guessed clock schedule.
bool whiteLightMockIntent(bool approved_policy, bool night_context,
                          bool lighting_requested, bool driver_qualified,
                          bool local_safe) {
    return approved_policy && night_context && lighting_requested &&
           driver_qualified && local_safe;
}
```

**Errors:** Unknown/stale state is not green, receipt mismatch does not trigger yellow, missing indicator explicitly unavailable; no blocking delay that prevents supervision. White-light failure or exposure failure is a separate degraded camera condition; do not invent a successful capture.

**Tests:** Unknown not green; fault priority; matching receipt starts one interval; duplicate does not extend it; 1999/2000 ms boundary; mute not resolve; white mock intent only for approved night context and lighting request; absent policy/configuration, day context, no request, unqualified driver or unsafe local state must refuse; test exposure/lighting failure, capture cancellation and unchanged yellow semantics. Use mock only until actual approval.

**Backend mapping:** P4 indicator intent and G04 lifecycle; actual notification/provider status and physical indicator result remain distinct. White is owner-defined camera illumination; coordinate actual firmware ownership and G03 capture readiness, and G04 fault reporting only through approved contracts. No new F01 message kind, inferred solar irradiance, or use of yellow as inference success.

## 13. Shared protocol implementation — backend mapping without invented APIs

**Purpose:** Give the team one clear integration boundary. Do not implement a separate REST agricultural engine on ESP32, copy Rule3 thresholds, or send arbitrary servo angles as backend commands.

**Library:** The chosen ESP32 MQTT client must support the required MQTT 5 features, QoS 1, nonretained messages and strict TLS CA/hostname verification and per-device mTLS. The ESP-IDF ESP-MQTT component is a candidate to evaluate with the selected SDK; a client that only supports MQTT 3.1.1 is not equivalent. JSON parser must detect duplicate keys before normalizing input and obey F01 strict UTF-8/number limits. Use the approved RFC8785 implementation and SHA-256 with portable vectors; naive sorted JSON is not JCS. No dependency or target build is approved by this guide.

**Inputs / outputs:** Verified node configuration and trusted session/time, measurements and approved commands → F01 bytes, correlated device claims and durable journal records. No guessed topic, endpoint, password, private key, node ID or calibration.

**Functions:** `connectVerifiedTransport()`, `encodeF01Telemetry()`, `validateIncomingF01()`, `verifyCommandAuthority()`, `lookupJournal()`, `reserveDurably()`, `emitAck()`, `emitResult()`, `reconcileOnReconnect()`.

**Logic:** Establish reviewed authenticated connection/session → validate incoming bytes and digest → verify current authority/target/scope/expiry → handle duplicate or conflict durably → local protection/admission → mock output while development gate active → send ACK/result with matching command ID and digest → reconcile uncertain state without repeating effects blindly. MQTT PUBACK, device ACK, device result, backend durable receipt and physical confirmation are five different things.

```mermaid
flowchart TD
 A[Raw incoming bytes] --> B{Strict schema / JCS digest?}
 B -- No --> X[Reject]
 B -- Yes --> C{Trusted session / scope / expiry?}
 C -- No --> X
 C -- Yes --> D{Journal lookup}
 D -- Duplicate --> E[Return recorded claim; no new action]
 D -- Conflict or unknown --> F[Reconciliation]
 D -- New --> G{Local safety and reservation valid?}
 G -- No --> X
 G -- Yes --> H[Mock request / record claim]
 H --> I[Correlated ACK / result]
```

**Pseudocode:** `parseStrict(raw); verifyDigest(); verifyTrustedSessionTargetExpiry(); consultJournal(); rejectConflictOrReturnDuplicate(); verifyLocalSafety(); reserveDurably(); dispatchMock(); recordAndReportClaim();` These operations are deliberately separate. Structural acceptance is not authorization.

**Code skeleton:** Inert prerequisite evaluation for host tests only. The true parser, authentication, journal, protection and result functions are implemented and tested separately by the team against P4.

```cpp
struct AdmissionChecks {
    bool schema, digest, authority, scope, time, unexpired;
    bool shared_gates, local_safety, journal_reservation;
};
bool mockAdmission(const AdmissionChecks& c) {
    return c.schema && c.digest && c.authority && c.scope && c.time &&
           c.unexpired && c.shared_gates && c.local_safety &&
           c.journal_reservation;
}
```

### 13.1 Exact F01 development reference (do not invent fields)

- Full envelope exactly `session_id`, `content`, `sha256`. SHA-256 is lowercase hex over RFC8785 canonical content; a digest is not an identity credential or signature. Preserve raw bytes separately.
- Content fields: `protocol_version`, `mode`, `environment`, `node_id`, `boot_id`, `direction`, `stream`, `sequence`, `event_id`, `kind`, `binding_revision`, `sent_at`, `body`. The P4 reference uses `f01-msg/3.0`. Stream equals kind. Strict UTF-8 JSON ≤65,536 bytes; reject duplicate keys, nonfinite and invalid numeric forms, unsafe integers, invalid timestamps and unknown fields. Do not serialize `Sample` or internal enums directly.
- Telemetry body contains `readings` (1–64 distinct channels). Each reading uses `channel_id`, `value`, `unit`, `quality`, `observed_at`, `provenance`. Exact types, enums, units, bindings and provenance come from the approved schema/profile; do not use example names as final registered channels. Missing values cannot be represented by arbitrary zero or NaN.
- Heartbeat carries the approved status and optional firmware version, not a blanket certification of healthy components.
- Main node receives command, sends telemetry/heartbeat/ACK/result and approved operation evidence. Camera node has separate credentials and capture contracts. Never publish to the broker-only `f04/trusted/` forwarding namespace.
- Absolute command expiry is mandatory even when MQTT5 transport expiry is present; do not reset expiry on reconnect. No retained commands. QoS1 duplicates are possible. No insecure TLS fallback. No automatic retry of uncertain physical effects.

### 13.2 Command and response mapping (body excerpts only)

These are descriptions of fields, not complete payloads, not valid standalone F01 packets, and not live commands. Use original P4 vectors for exact complete bytes and expected SHA-256. The actual farm/plot/device identity and approved version are supplied by General Central.

| Action | Internal intent | Wire resource/intent | Exact parameters |
|---|---|---|---|
| Pump run | `pump_run` | `pump / run` | `authorized_runtime_s` finite >0 from backend |
| Pump stop | `pump_stop` | `pump / stop` | `{}` |
| Window A or B | `window_state` | `window / set_state` | `desired_state` = `open` or `closed` |

Command body includes `command_id`, `operation_id`, `operation_version`, `resource_type`, `resource_key`, `intent`, `parameters`, `expires_at`. Operation version is positive, not hard-coded 1. ACK binds command ID/digest and `received` or `rejected`. Result also binds resource, outcome (`completed`, `failed`, `unknown`), result kind, observation time and evidence variant. Do not use a generic `success:true` as a replacement. Consult the exact current approved schema before implementation.

### 13.3 Use the existing P4 files, not new invented contracts

**Pinned official P4 tree (development handoff):** `916d80ad08307e345d620b7474284710567bb830`.

- `COMMAND_AND_RECEIPT_CONTRACTS.md` — exact intent mapping and response semantics.
- `WIRE_MESSAGE_CONTRACT_REFERENCE.md` — exact F01 structure, types and raw-boundary rules.
- `MQTT_TLS_AND_TRANSPORT_PROFILE.md` — transport profile and limits.
- `COMMAND_AND_SAFETY_STATE_MACHINES.md` — existing mock supervision and unresolved physical boundaries.
- `HARDWARE_MEASUREMENT_AND_BINDING_MATRIX.md` — existing intended inventory and mapping constraints.
- `conformance/CP06_PORTABLE_VECTOR_INDEX.json` — source-pinned raw vector index.
- `vectors/valid/v3-command_window_a.wire`, `vectors/valid/v3-command_window_b.wire`, `vectors/valid/v3-ack_window_b.wire`, `vectors/valid/v3-result_window_b.wire` — offline test vectors; no live authority.
- `conformance/CP06_FINAL_SHARED_DEPENDENCY_STATUS.json` — SC01–SC04 and other shared gates as recorded at P4 publication. Do not infer current closure from old labels; request General Central's latest source-backed disposition.
- `conformance/CP06_STAGED_BACKEND_INTEROPERABILITY_PLAN.md` — future approved staged integration.

P4 reference files: https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence/tree/916d80ad08307e345d620b7474284710567bb830/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/docs/M3/parallel/P4-embedded

F05 accepted software-simulation source: `9e1b164f7572885de40cee7f06526da78ada8907`; final Central handoff record: `cf6ec59634987594c0a07ade0611f405cc4826ee`. These do not authorize physical devices or prove that P4's older examples are the final deployed contract. The successor must reconcile and issue exact latest approved bindings, enrollment, topics, provisioning and staging configuration, including G03/G04 dependencies as applicable.

**Errors:** Invalid raw JSON/digest; wrong version, node, boot, scope, expired command; duplicate/conflict; missing trusted time, TLS or storage failure; reconnect and uncertain outcome. Reject, inhibit or reconcile according to the exact approved protocol. Do not guess status labels or publish secret material.

**Tests:** Run the existing positive/negative raw vectors unchanged; exact canonical bytes/hash; malformed UTF-8/duplicates; stale/foreign commands; same ID same digest no extra effect; same ID conflicting digest refusal; exact window A/B routing; MQTT expiry and device absolute expiry independently; retained command refusal; restart and revocation; no insecure fallback. Target-language conformance and actual live integration remain separate from host logic tests.

## 14. Implementation checklist and return package

### 14.1 What to do now (no dependence on unfinished G06)

| Task | Completion evidence |
|---|---|
| Confirm only present hardware | Part/revision list, verified board and existing connection map, absent items explicitly recorded |
| Implement individual drivers | Buildable source and actual/fixture sample logs per sensor, errors and units |
| Implement independent resource abstractions | Separate pump/A/B mocked state, no fabricated feedback |
| Implement local supervision and durable journal | Reset/disconnect/expiry/duplicate/conflict tests; no hidden physical restart |
| Implement strict codec and transport abstraction | P4 vector results, exact dependency lock, offline tests |
| Prepare actual hardware evidence | Only approved safe test scope; return as-built configuration and calibration records |
| Integrate with backend when authorized | General Central-issued contract, verified test identity/config, exact target build and correlated receipts |

### 14.2 Before selecting a library or writing a hardware constant

Fill in this table from the team's actual equipment/manuals. Keep unknown items `UNRESOLVED`. No new parts are requested.

| Configuration | Team entry | Evidence |
|---|---|---|
| Actual ESP32 board/framework/version | UNRESOLVED | Board photo/revision and build manifest |
| I2C pins, addresses, bus settings | UNRESOLVED | As-built map + actual device manual |
| Soil UART/RS485 settings and registers/scales | UNRESOLVED | Exact probe manual and raw frames |
| MQ-135 ADC config, safe input and readiness | UNRESOLVED | Actual module documentation/review |
| Flow counter config and calibration | UNRESOLVED | Measured calibration report |
| Relay inactive polarity / actual pump protection | UNRESOLVED | Qualified as-built and safety evidence |
| A/B servo pins, mechanics, feedback limitations | UNRESOLVED | Actual hardware review and tests |
| OV3660 camera driver, board profile and frame settings | UNRESOLVED | Exact sensor identity and actual target build |
| Low/high float switch GPIO, polarity, placement, debounce/freshness | UNRESOLVED | Reviewed as-built and independent wet/dry/contradiction tests |
| Red/green/yellow/white LEDs, buzzer, transistors/resistors | UNRESOLVED | Exact hardware, approved white-light timing/driver/thermal review |
| LM2596 ×3 branch settings and pump/relay load | UNRESOLVED | Actual reviewed power/thermal and hydraulic evidence |
| Backend-approved node/bindings/topics/credentials | UNRESOLVED | General Central issuance; secrets never in repository |

### 14.3 Return to General Central

Return actual main-node source and build files; separate OV3660 camera-node project; dependency versions and toolchain; reviewed configuration (redacted); source SHA, binaries and SHA-256 as available; test matrix, raw sanitized logs, actual sensor quality/units and calibration evidence; mock actuator and negative tests; unresolved prerequisites and actual absent components. Include the exact scope of every physical observation and whether it was independently qualified. No declaration of final interoperability from a local compilation or servo motion alone.

Use the original P4 `handoff/team_delivery/TEAM_RETURN_GUIDE.md` and deliverable matrix. This practical guide does not supersede those requirements. Keep actual actuator execution disabled until the responsible reviewers and owner approve the specific hardware scope. Missing protection means reduced operating scope, never bypass.

### 14.4 Suggested test record format

```text
TEST_ID=SOIL-CRC-NEGATIVE
SOURCE_SHA=<actual commit>
FRAMEWORK_AND_VERSION=<actual version>
INPUT=<fixture identity, not credentials>
EXPECTED=reject invalid frame without valid measurements
OBSERVED=<actual result>
RESULT=PASS|FAIL|NOT_RUN
EVIDENCE=<sanitized file path>
```

**Qualification status:** This is a practical implementation guide and host-side logic skeleton, not finished ESP32 firmware. Real library selection, pin assignment, Modbus decoding, command authentication, persistent journal, timing, physical safety, target builds and full integration are the team's and General Central's remaining work. Do not claim that these illustrative functions alone satisfy P4.

## 15. High and low float switches — two discrete safety observations

**Purpose:** Determine whether the water source is below the low switch, between the switches, or at/above the high switch. The owner specifies exactly one switch at the bottom/lower tank level and one at the top/upper tank level. Exact mounting heights, orientation and polarity remain for the team to verify. These are discrete observations, not continuous water-level percentage.

**Library:** Existing framework digital-input and monotonic-time HAL; no pin number, electrical polarity or debounce interval is assumed. Use independent, reviewed GPIO/input configuration for each switch.

**Inputs / outputs:** Two independently sampled contacts, each with approved polarity, freshness, quality and installation/placement evidence → internal normalized wet/dry observations and `BelowLow`, `Between`, `AtOrAboveHigh`, or `Unknown`. These names are internal, not wire enums.

**Functions:** `readLowContact()`, `readHighContact()`, `normalizeContact()`, `classifyTank()`, `publishSwitchObservations()`, `tickPumpProtection()`.

**Logic:** Verify configuration and polarity for each contact → acquire independently and apply reviewed debounce → require fresh valid observations from one scoped tank → normalize wet/dry → classify. Below-low and contradictory/unknown states inhibit new runs. Between/above-high are evidence only; all other pump authority, flow and local protection gates still apply. High wet + low dry is contradictory for correctly ordered sensors; do not hide it. Loss of a reading while running triggers the approved independent local protective behavior, not an automatic restart. Never assume that wiring HIGH means sufficient water.

```mermaid
flowchart TD
 A[Read two independent contacts] --> B{Both fresh / mapped / valid?}
 B -- No --> U[Unknown / inhibit]
 B -- Yes --> C{Low wet?}
 C -- No --> D{High wet?}
 D -- Yes --> U
 D -- No --> L[Below low / inhibit]
 C -- Yes --> E{High wet?}
 E -- No --> M[Between]
 E -- Yes --> H[At or above high]
 M --> G[Other safety gates still required]
 H --> G
```

**Pseudocode:** `if either unknown/stale or placements unverified: unknown; else if low dry and high wet: unknown; else if low dry: below_low; else if high dry: between; else: at_or_above_high; never output percent.`

**Code skeleton:** Pure host logic, not a GPIO or physical control driver. Adapter supplies `Wet`/`Dry` only after verification and freshness checks.

```cpp
enum class ContactObservation { Unknown, Dry, Wet };
enum class TankBand { Unknown, BelowLow, Between, AtOrAboveHigh };
TankBand classifyTank(ContactObservation low, ContactObservation high,
                      bool placement_verified, bool fresh_pair) {
    if (!placement_verified || !fresh_pair ||
        low == ContactObservation::Unknown || high == ContactObservation::Unknown)
        return TankBand::Unknown;
    if (low == ContactObservation::Dry)
        return high == ContactObservation::Wet ? TankBand::Unknown : TankBand::BelowLow;
    return high == ContactObservation::Wet ? TankBand::AtOrAboveHigh : TankBand::Between;
}
bool tankEvidenceSufficient(TankBand band) {
    return band == TankBand::Between || band == TankBand::AtOrAboveHigh;
}
// Evidence is NOT permission to run the pump.
```

**Errors:** Unverified polarity, missing contact, stale sample, inconsistent placement, contact/bus failure, contradictory observations → unknown, inhibit affected physical path. No assumed level percentage; preserve each observation and its provenance.

**Test cases:** Dry/dry → below; wet/dry → between; wet/wet → at/above high; dry/wet → unknown; either contact unknown → unknown; stale pair → unknown; wrong placement → unknown; changes during run → approved protective action only; restart → no automatic resumption. Verify polarity using actual physical evidence separately, not by changing expected outcomes.

**Backend mapping:** The verified F05 baseline `services/water_source.py` accepts a structured **single** float-switch state with explicit `closed_when_sufficient` or `closed_when_low` polarity and freshness/quality/provenance. `services/pump_simulation.py` consumes that resolver; legacy `rules/rule4_dynamic.py` percent-based input is a different path. Do not manufacture a percentage or silently collapse two switches into one when contradictory. General Central must reconcile actual paired-channel binding, normalize both observations with reviewed polarity, preserve high and low independently, and prove an authorized adapter to the existing structured water-source contract (or approve a versioned extension if necessary). F01 wire schema is frozen; internal names above are not new protocol fields. Real commissioning and physical permission remain pending.

## 16. Catalog revision and Backend alignment

The companion JSON is the owner-confirmed procurement scope, not an active runtime registry. It preserves historical hardware references where applicable but does not overwrite V1/V2. See the companion `AgriSense_Hardware_V3_1_Backend_Alignment.md` for source findings, explicit diffs, import requirements and the bounded directive for the successor. No new purchases, guessed values, silent feature substitutions, live outputs, or source mutation are authorized by this guide.

**Guide verification (revision 2.1):** All 14 C++ blocks passed a combined host syntax check (`g++ -std=c++17 -Wall -Wextra -fsyntax-only`, exit 0). Adapter declarations remain unimplemented; this is not target qualification. The new pure tank-classification function also passed 12 host assertions covering all four wet/dry combinations, unknown, stale and unverified placement, and sufficiency checks. The added white-light mock intent passed six host assertions for each required guard and the all-true case. No MCU build or live hardware test is claimed.
