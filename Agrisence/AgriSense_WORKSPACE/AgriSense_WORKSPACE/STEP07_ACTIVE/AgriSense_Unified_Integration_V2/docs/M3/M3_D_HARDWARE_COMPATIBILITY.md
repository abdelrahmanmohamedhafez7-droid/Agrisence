# M3-D — Hardware Compatibility (Owner Inventory V1)

**Status:** compatibility audit only — NO actuation, NO fabrication
**Companion:** `docs/M3/OWNER_HARDWARE_INVENTORY_V1.json`

---

## 1. Owner hardware inventory (relevant entries)

| HW ID | Component | Key property | M3-D status |
|---|---|---|---|
| HW-612 | YF-S401 flow sensor | Pulse-output, 0.3–6 L/min, UNVERIFIED_SPEC | **NO actuation.** Pulse-output flow evidence would require a validated flow→time adapter; not implemented; never reported as measured flow |
| HW-613 | Tank float switch | Discrete (ON/OFF), NOT a continuous percentage | **M3-D contract.** Switch semantics require explicit polarity and are never treated as a % level; never fabricated into a percentage |
| HW-611 | BME280 (weather) | Air temperature/humidity | Weather context only — not an irrigation authority |
| HW-614 | MQ-135 | Air quality | Not used in irrigation decisions |
| ZTS-3002 | Capacitive sensor | Not auto-classified as calibrated VWC | **Not registered as calibrated VWC.** Only trusted when explicitly reported as %VWC with method `capacitive_calibrated` |
| R385 | Pump | Unverified | No physical command; no pump actuator |
| JQC3F-05VDC-C | Relay | 5VDC | Not used; no relay command |
| ESP32-WROOM-32 | Controller | Not connected | Not connected in this release |
| RS485-TTL 3.3V | Serial bus | Not connected | Not connected in this release |

## 2. Compatibility rules

1. No physical pump, valve, relay or controller is connected or exercised in this milestone.
2. The float switch is the **only** hardware-class input the M3-D water-source contract
   recognizes in its current scope. The contract requires explicit polarity and is
   never elevated to continuous percentage.
3. The YF-S401 flow sensor is **not** silently treated as a continuous flow-meter:
   no flow→time adapter exists; `actual_flow_ml` in the decision path is
   caller-supplied evidence (never fabricated, never a measurement).
4. The ZTS-3002 capacitive sensor is NOT auto-classified as calibrated VWC;
   method + unit + quality + provenance must be explicitly supplied.
5. The pump is never told to run; `pump_on` is always `False` in the decision path
   and `simulated_pump_running` is a separate, explicit simulated flag.
6. The relay (JQC3F-05VDC-C) is never driven; no physical actuation of any kind exists.

## 3. Compatibility boundary

This is a **compatibility audit only**. No hardware component in the owner inventory
is authorized for physical actuation in this milestone. M3-E/M3-F/M3-G/M4 are out of scope.
