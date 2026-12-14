# AgriSense Embedded Team Implementation Guide v0.1.0

Development handoff • English • Official accepted entry `f403a7cc9792388277b1a115dd1da71939e3a851` • Immutable BASE `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`.

**No device, broker, upload, flash, physical actuation or deployment authorization. CP01–CP06 accepted only within their documented scope. CP07 candidate pending independent review.**

Read START_HERE.md, then chapters in order. The guide provides the implementation narrative; exact field definitions, per-component obligations and transition tables are linked supporting specifications. All physical configuration remains unresolved until actual team evidence is approved.


## 01. Project purpose and system overview

Develop two independently identified firmware projects for truthful sensing and locally constrained execution. Backend owns agricultural decisions and operation scope; firmware enforces current local eligibility and independent protection. This handoff is a development reference, not installed firmware or commissioning approval. Start with T00/T01, keep outputs disconnected by design, and return source/build/test evidence before requesting later gates.

Accepted specification: [contracts/CONTRACT_MANIFEST.json](contracts/CONTRACT_MANIFEST.json).


## 02. Full system architecture and team responsibilities

The main node owns acquisition, pump/window abstractions and local protection/indications. The camera owns its request identity, bounded image buffers and transfer history. General Central owns final shared issuance, authentication, consumer admission and durable receipt contracts. Qualified hardware specialists own electrical/mechanical review. Owner authorization and independent review gate later physical execution. Shared code must not mean shared mutable identity or journals.

Accepted specification: [architecture/FIRMWARE_MODULE_RESPONSIBILITY_MATRIX.json](architecture/FIRMWARE_MODULE_RESPONSIBILITY_MATRIX.json).

```mermaid
flowchart LR
 Backend[Backend agricultural authority / shared owners] -->|approved future command| Main[Main node: local safety and acquisition]
 Main -->|truthful measurements / claims| Backend
 Backend -->|future G03 request| Cam[Independent camera node]
 Cam -->|image metadata / future bytes and receipt| Backend
 Review[Qualified hardware review] -. gates .-> Main
 Review -. gates .-> Cam
```


## 03. Main-node and camera-node separation

Produce two complete source projects and independent build artifacts. Main and camera have separate credentials, boot/session/stream continuity, configuration namespaces, queues and persistence. Camera cannot issue pump/window operations, and image success cannot clear a main inhibit. A reset or upload on one node cannot reset the other node’s protection obligations.

Accepted specification: [architecture/MAIN_NODE_ARCHITECTURE.md](architecture/MAIN_NODE_ARCHITECTURE.md).


## 04. Six supported user journeys and conditional feature applicability

J1/J2 open-field selected/recommended preplant and J4/J5 greenhouse selected/recommended preplant are advisory only: no actuation or disease invocation. J3 existing open-field crop may have independently supplied Rule4 irrigation but no greenhouse window branch. J6 existing greenhouse may separately supply Rule3 climate/window and Rule4 irrigation branches. Optional Rule5 image analysis is separate, never an actuation trigger. Crop profile support is not registered model support; the accepted census identifies tomato/cucumber only where registered, never an unknown-crop default or universal registry.

Accepted specification: [safety/JOURNEY_ACTUATION_ELIGIBILITY_MATRIX.json](safety/JOURNEY_ACTUATION_ELIGIBILITY_MATRIX.json).

|Journey|Environment|Scenario|Accepted plan|Physical authority|
|---|---|---|---|---|
|J1|open_field|plant_selected_crop|rule1, weather_context, rule2|None|
|J2|open_field|recommend_crop|rule1, weather_context, rule2|None|
|J3|open_field|monitor_existing_crop|rule1, weather_context, rule4, disease_model, rule5|None|
|J4|greenhouse|plant_selected_crop|rule1, greenhouse_observations, rule2|None|
|J5|greenhouse|recommend_crop|rule1, greenhouse_observations, rule2|None|
|J6|greenhouse|monitor_existing_crop|rule1, climate_model, rule3, rule4, disease_model, rule5|None|


## 05. Hardware inventory and component roles

The component ledger below reproduces the 26 intended component identities and roles. Nominal voltages/currents in inventory names are labels, not approved operating ratings. Owner-reported wiring is not verified as-built evidence. Resolve exact board, revision, pin/bus/power/driver/load facts before driver activation. Additional unconfirmed parts and inventory differences remain explicit in the source matrix.

Accepted specification: [hardware/HARDWARE_RESPONSIBILITY_MATRIX.json](hardware/HARDWARE_RESPONSIBILITY_MATRIX.json).


### HW-620 — ESP32-WROOM-32 DevKit V1 38-pin

Intended inventory quantity: 1; not a verified installation count.

- Function: Main sensor/control node (sensors, pump, two windows, indicators, safety). Project: main_node. Interface/driver: board HAL/config.
- Observation/output: Main sensor/control node (sensors, pump, two windows, indicators, safety). Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Requires future electrical, communication, isolation and load verification.; WiFi/Bluetooth, ADC, I2C, SPI and RS485 are NOT claimed enabled or wired.; Pin count, boot/strap behaviour, ADC-Wi-Fi coexistence and GPIO availability for dual-window + indicators must be reviewed before any pin map is frozen (gate A01/D4).; This is the intended commissioning boundary, NOT an installed asset.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-624 — ESP32-CAM AI-Thinker + OV2640

Intended inventory quantity: 1; not a verified installation count.

- Function: Color image node (automatic/embedded JPEG capture, status, HTTPS upload). Project: camera_node. Interface/driver: camera board HAL.
- Observation/output: Color image node (automatic/embedded JPEG capture, status, HTTPS upload). Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Fixed camera observes only its field of view.; Color JPEG from OV2640; backend performs RGB conversion and per-model preprocessing.; No disease inference runs on the MCU.; Programming via FTDI (HW-628); logic level and power arrangement must be verified before connecting.; PSRAM/config, lighting and framing affect usable images; camera-domain model performance must be validated on independent labeled data, not assumed from model confidence.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-611 — BME280 temperature/humidity/pressure sensor

Intended inventory quantity: 1; not a verified installation count.

- Function: Indoor air temperature, relative humidity and pressure measurement. Project: main_node. Interface/driver: I2C environmental driver candidate.
- Observation/output: Indoor air temperature, relative humidity and pressure measurement. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; One BME280 cannot observe two locations: indoor AND outdoor context cannot be obtained simultaneously from this single device.; Pressure is NOT consumed by the current model contract.; No datasheet verification, calibration or range verification is performed; ranges assumed from the intended part class only.; Missing outdoor/second-location observations must remain explicit unavailable inputs, never fabricated.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-615 — ZTS-3002 7-in-1 soil sensor, RS485

Intended inventory quantity: 1; not a verified installation count.

- Function: Soil moisture, temperature, EC, pH and device-reported NPK measurement (RS485); NOT soil depth. Project: main_node. Interface/driver: RS485 protocol driver; exact manual/register map unresolved.
- Observation/output: Soil moisture, temperature, EC, pH and device-reported NPK measurement (RS485); NOT soil depth. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Device-reported NPK registers are EC-derived placeholders unless measurement method and provenance are verified against the exact matching manual; NPK method distinction must stay visible in results.; Exact register map, electrical details and measurement method must be verified against the exact matching manual before any claim is made.; RS485 transport and register mapping are UNVERIFIED.; Depth is NOT a measured quantity; no IP68 rating verification is performed.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-616 — BH1750 digital light intensity sensor (I2C)

Intended inventory quantity: 1; not a verified installation count.

- Function: Light intensity (lux) measurement. Project: main_node. Interface/driver: I2C illuminance driver.
- Observation/output: Light intensity (lux) measurement. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; BH1750 lux is NOT global solar irradiance (Iglob, W/m²) and NOT verified PPFD/DLI.; Lux must not be substituted for Iglob in model features without an explicit, documented and validated spectral conversion.; The existing daylight lux-to-PPFD estimate is estimated and uncalibrated.; NO dedicated PPFD/PAR or radiation sensor is in the inventory.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-614 — MQ-135 air quality sensor

Intended inventory quantity: 1; not a verified installation count.

- Function: Raw air-quality indicator ONLY — explicitly NOT a calibrated CO2 measurement. Project: main_node. Interface/driver: ADC raw acquisition.
- Observation/output: Raw air-quality indicator ONLY — explicitly NOT a calibrated CO2 measurement. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; MQ-135 is cross-sensitive (NH3, alcohol, benzene, smoke, etc.) — raw gas response ≠ CO2 ppm.; Its raw signal MUST NOT be treated as a trustworthy measured CO2 ppm value or fed into model CO2 features as if calibrated.; No datasheet-verified CO2 range or response curve is in scope.; A true CO2 sensor is an unconfirmed engineering addition, NOT part of the confirmed BOM (see engineering_additions_not_confirmed_purchased).
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-612 — YF-S401 water flow sensor

Intended inventory quantity: 1; not a verified installation count.

- Function: Flow pulses for irrigation flow/volume feedback (Rule 4) — calibrate actual flow/volume. Project: main_node. Interface/driver: pulse counter HAL.
- Observation/output: Flow pulses for irrigation flow/volume feedback (Rule 4) — calibrate actual flow/volume. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Pulse output requires a calibrated pulse-to-flow and pulse-to-volume conversion verified against the actual pump/flow setup.; No calibration constant or pulses-per-liter value is recorded in this milestone.; Actual pump compatibility and deliverability must be verified before any use.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-613 — Float switch (tank level)

Intended inventory quantity: 2; not a verified installation count.

- Function: Discrete low/high tank-level safety signals for irrigation — never an invented tank percentage. Project: main_node. Interface/driver: two independent digital inputs; polarity unresolved.
- Observation/output: Discrete low/high tank-level safety signals for irrigation — never an invented tank percentage. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Provides discrete (on/off) level information ONLY; continuous tank percentage must NOT be fabricated from float switches.; Two floats support below-low / between / above-high / contradictory-unknown states only after commissioned polarity is known.; No calibration, switching point or dead-band verification is performed.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-617 — R385 DC 12V pump

Intended inventory quantity: 1; not a verified installation count.

- Function: Bounded irrigation water delivery (Rule 4). Project: main_node. Interface/driver: pump output interface via reviewed power stage.
- Observation/output: Bounded irrigation water delivery (Rule 4). Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Requires future electrical verification and local safety interlocks (dry-run, flow mismatch, bounded dosing).; No command-state, flow or delivered-volume verification is performed.; V1 recorded this part class as 'DC 6-12V mini aquarium water pump R385'; the plan records 12V — exact operating voltage, head/flow curve and duty limits must be verified against the actual unit before commissioning.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-619 — 5V single-channel relay module

Intended inventory quantity: 1; not a verified installation count.

- Function: Pump switching. Project: main_node. Interface/driver: relay switching HAL; inactive polarity unresolved.
- Observation/output: Pump switching. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; V1 recorded an active-low JQC3F-05VDC-C variant; exact module and contact rating must be confirmed.; Intended for the pump path ONLY; vent actuation is via SG90 servos (HW-623).; Inductive-load suppression for the pump motor is not yet in the confirmed BOM (see engineering additions).; Requires future electrical verification and local safety interlocks; no switching-duration or load verification is performed.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-623 — SG90 micro servo motor

Intended inventory quantity: 2; not a verified installation count.

- Function: Window A and Window B actuators (greenhouse dual-window ventilation). Project: main_node. Interface/driver: two independent PWM command interfaces; NOT position feedback.
- Observation/output: Window A and Window B actuators (greenhouse dual-window ventilation). Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; A commanded PWM angle is NOT a verified window position; no position feedback path is in the confirmed BOM.; Do NOT assume SG90 torque is adequate for the actual window load; mechanical load review required (gate D5/C04).; Two servos give each window independent identity; a single shared command must not be recorded as two confirmed results.; Requires future electrical verification, separate supply branch (HW-622) and local safety interlocks.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-618 — MAX3485 RS485-TTL 3.3V interface module

Intended inventory quantity: 1; not a verified installation count.

- Function: Soil bus interface (RS485 bridge for ZTS-3002). Project: main_node. Interface/driver: RS485 transceiver interface candidate.
- Observation/output: Soil bus interface (RS485 bridge for ZTS-3002). Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; 3.3V TTL levels require correct level translation; no isolation is claimed.; V1 recorded this part class without a chip designation; MAX3485 is the plan's named candidate — exact module must be confirmed.; Requires future electrical, protocol and isolation verification; not wired in this milestone.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-621 — 12V 5A power supply

Intended inventory quantity: 1; not a verified installation count.

- Function: shared physical infrastructure; team must document both board allocations. Project: main_node. Interface/driver: passive mechanical/electrical accessory; no runtime firmware driver.
- Observation/output: Power candidate for actuators and converter input — load/peak verification required. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Sufficiency of 12V/5A for pump + two servos + control electronics simultaneously is NOT assumed; load/peak budget required (gate A01).; Requires future electrical, isolation and load verification; no supply, ripple or grounding verification is performed.; AC/DC input certification is NOT verified here; mains work only by a qualified person.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-622 — XL4015 DC-DC buck converter

Intended inventory quantity: 2; not a verified installation count.

- Function: shared physical infrastructure; team must document both board allocations. Project: main_node. Interface/driver: passive mechanical/electrical accessory; no runtime firmware driver.
- Observation/output: Separate 5V control/servo supply branches. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; No thermal, ripple or actual-output verification is performed.; No claim that the reported 5A continuous rating is achievable at high-voltage input.; Two converters are intended to isolate control and servo loads; branch loading must be budgeted (gate A01).
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-625 — Red/green/yellow LED indicators

Intended inventory quantity: 3; not a verified installation count.

- Function: Local indicators: red = fault/unsafe, green = healthy/fresh status, yellow = confirmed image upload receipt. Project: main_node. Interface/driver: indicator output HAL.
- Observation/output: Local indicators: red = fault/unsafe, green = healthy/fresh status, yellow = confirmed image upload receipt. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Yellow indicates durable backend upload receipt only — NOT model accuracy or disease correctness.; Colour semantics must not be redefined without an owner decision; green is required local healthy/fresh status only.; Current limiting via220 Ω candidates (HW-629); exact LED forward voltage must be checked.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-626 — Active 5V buzzer

Intended inventory quantity: 1; not a verified installation count.

- Function: Local critical alarm (fault/unsafe). Project: main_node. Interface/driver: nonblocking buzzer interface.
- Observation/output: Local critical alarm (fault/unsafe). Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Mute must remain distinct from fault resolution.; Driven via 2N2222 candidate (HW-627); current draw must be budgeted against the 5V branch.; Requires inductive/transient review; suppression is an unconfirmed engineering addition.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-627 — 2N2222 NPN transistor

Intended inventory quantity: 1; not a verified installation count.

- Function: Buzzer driver candidate. Project: main_node. Interface/driver: switching stage; electrical design unresolved.
- Observation/output: Buzzer driver candidate. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Base drive via 1 kΩ candidate (HW-630) must be verified against actual buzzer current and MCU logic level.; No flyback/transient suppression component is yet in the confirmed BOM.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-628 — FTDI USB-TTL adapter

Intended inventory quantity: 1; not a verified installation count.

- Function: Camera (and controller) programming interface. Project: camera_node. Interface/driver: external programming accessory; no runtime driver.
- Observation/output: Camera (and controller) programming interface. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Logic level and power arrangement must be verified before connecting to ESP32-CAM; 5V vs 3.3V wiring errors can damage boards.; Programming tool only; not part of the deployed sensor/actuator path.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-629 — 220 Ω resistor

Intended inventory quantity: 3; not a verified installation count.

- Function: LED current limiting candidate. Project: main_node. Interface/driver: passive mechanical/electrical accessory; no runtime firmware driver.
- Observation/output: LED current limiting candidate. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Value is a candidate only; must be recomputed from actual LED forward voltage and desired current.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-630 — 1 kΩ resistor

Intended inventory quantity: 1; not a verified installation count.

- Function: Transistor base drive candidate. Project: main_node. Interface/driver: passive mechanical/electrical accessory; no runtime firmware driver.
- Observation/output: Transistor base drive candidate. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Value is a candidate only; must be verified against buzzer current, transistor gain and MCU logic level.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-631 — Jumper wires

Intended inventory quantity: 1; not a verified installation count.

- Function: shared physical infrastructure; team must document both board allocations. Project: main_node. Interface/driver: passive mechanical/electrical accessory; no runtime firmware driver.
- Observation/output: Low-current prototyping interconnect. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Low-current prototyping ONLY — no high-current loads (pump, servo supply) through breadboard/jumper wiring.; Not acceptable as permanent field wiring; safe terminals/wiring are an unconfirmed engineering addition.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-632 — Breadboard

Intended inventory quantity: 1; not a verified installation count.

- Function: shared physical infrastructure; team must document both board allocations. Project: main_node. Interface/driver: passive mechanical/electrical accessory; no runtime firmware driver.
- Observation/output: Low-current prototyping only. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; No high-current loads through breadboard (pump and servo power must not route through it).; Not acceptable inside a commissioned enclosure as final wiring.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-633 — 6 mm ID hose

Intended inventory quantity: 2; not a verified installation count.

- Function: Irrigation water line. Project: main_node. Interface/driver: passive mechanical/electrical accessory; no runtime firmware driver.
- Observation/output: Irrigation water line. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Actual inner diameter, fittings and achievable flow must be verified against pump and sensor specs.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-634 — Hose connectors

Intended inventory quantity: 4; not a verified installation count.

- Function: Irrigation line fittings. Project: main_node. Interface/driver: passive mechanical/electrical accessory; no runtime firmware driver.
- Observation/output: Irrigation line fittings. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Exact thread/type and leak-free fit with YF-S401 (G1/8) and pump outlets must be verified; no leakage claim is made.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-635 — IP65 enclosure

Intended inventory quantity: 1; not a verified installation count.

- Function: shared physical infrastructure; team must document both board allocations. Project: main_node. Interface/driver: passive mechanical/electrical accessory; no runtime firmware driver.
- Observation/output: Protection for main electronics. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Ingress rating and internal heat rise must be validated for the actual assembly; IP65 rating itself is unverified.; Sensor openings (soil cable gland, camera window, vent paths) can defeat ingress protection if not designed.
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


### HW-636 — Camera mount

Intended inventory quantity: 1; not a verified installation count.

- Function: Fixed mounting for the ESP32-CAM node. Project: camera_node. Interface/driver: passive mechanical/electrical accessory; no runtime firmware driver.
- Observation/output: Fixed mounting for the ESP32-CAM node. Qualification: INTENDED_INVENTORY.
- Configuration: Exact part/revision/manual; Approved as-built pin/bus/power mapping; unresolved until supplied; Fixed camera observes only its field of view; framing/focus/lighting affect every downstream inference.; Framing and focus must be validated during camera setup (gate C03).
- Validation: Annotated schematic/netlist/photos; Team datasheet and actual part correspondence; Qualified review; isolated test logs before commissioning
- Failure/calibration: No fabricated healthy state; unavailable observations stay absent/unknown; outputs disabled or approved local safe state; no automatic operation resume; Approved profile/method/reference/uncertainty for measurements; travel/load/interface characterization for outputs; not applicable as measurement calibration for passive parts.
- Outstanding as-built facts: exact approved part/revision, pin/bus/power/load/manual and applicable calibration remain unresolved unless actual qualified evidence is returned.


Additional inventory sections (verbatim structured values; not silently adopted):
```json
{
  "unconfirmed_additions": [
    {
      "id": "ADD-01",
      "item": "Independent position feedback for each window (candidate: 4 limit switches)",
      "status": "NOT_CONFIRMED_PURCHASED",
      "rationale": "A commanded PWM angle or limit label is not position feedback; confirmed-position automation is blocked without it (gates D5/C04). Two windows need independent feedback each.",
      "relevant_milestone": "M4-A/M4-C",
      "classification": "UNCONFIRMED_ENGINEERING_ADDITION",
      "approved": false
    },
    {
      "id": "ADD-02",
      "item": "Appropriate white lighting for the camera zone",
      "status": "NOT_CONFIRMED_PURCHASED",
      "rationale": "Color JPEG inference quality depends on lighting; indoor/night captures without lighting are not domain-valid.",
      "relevant_milestone": "M4-C",
      "classification": "UNCONFIRMED_ENGINEERING_ADDITION",
      "approved": false
    },
    {
      "id": "ADD-03",
      "item": "Fuses",
      "status": "NOT_CONFIRMED_PURCHASED",
      "rationale": "Overcurrent protection for pump/servo branches; required for electrical safety review.",
      "relevant_milestone": "M4-A",
      "classification": "UNCONFIRMED_ENGINEERING_ADDITION",
      "approved": false
    },
    {
      "id": "ADD-04",
      "item": "Inductive-load suppression (e.g., flyback diodes for relay/buzzer)",
      "status": "NOT_CONFIRMED_PURCHASED",
      "rationale": "Relay coil and motor switching transients can reset or damage the controller.",
      "relevant_milestone": "M4-A",
      "classification": "UNCONFIRMED_ENGINEERING_ADDITION",
      "approved": false
    },
    {
      "id": "ADD-05",
      "item": "Safe terminals and permanent wiring",
      "status": "NOT_CONFIRMED_PURCHASED",
      "rationale": "Breadboard/jumper wiring is prototyping-only; commissioned assemblies need proper terminals and wire gauges.",
      "relevant_milestone": "M4-A/M4-C",
      "classification": "UNCONFIRMED_ENGINEERING_ADDITION",
      "approved": false
    },
    {
      "id": "ADD-06",
      "item": "Emergency disconnect",
      "status": "NOT_CONFIRMED_PURCHASED",
      "rationale": "Manual power isolation independent of software.",
      "relevant_milestone": "M4-C",
      "classification": "UNCONFIRMED_ENGINEERING_ADDITION",
      "approved": false
    },
    {
      "id": "ADD-07",
      "item": "Mechanical stops for windows",
      "status": "NOT_CONFIRMED_PURCHASED",
      "rationale": "Prevents over-travel/mechanical binding independent of servo command.",
      "relevant_milestone": "M4-C",
      "classification": "UNCONFIRMED_ENGINEERING_ADDITION",
      "approved": false
    },
    {
      "id": "ADD-08",
      "item": "GPIO expander or different actuator (after pin/power/load review)",
      "status": "NOT_CONFIRMED_PURCHASED_CANDIDATE",
      "rationale": "May be required if two servos + indicators + buzzer + sensors exceed safe GPIO/power budget; decision gated at A01.",
      "relevant_milestone": "M4-A",
      "classification": "UNCONFIRMED_ENGINEERING_ADDITION",
      "approved": false
    },
    {
      "id": "ADD-09",
      "item": "True CO2 sensor (if required for a real climate contract)",
      "status": "NOT_CONFIRMED_PURCHASED_CANDIDATE",
      "rationale": "MQ-135 raw response is not CO2 ppm; cucumber model CO2 feature and Rule 3 CO2 factor cannot be honestly sourced from MQ-135.",
      "relevant_milestone": "F01/C02 (D6)",
      "classification": "UNCONFIRMED_ENGINEERING_ADDITION",
      "approved": false
    },
    {
      "id": "ADD-10",
      "item": "External reference measurements (outdoor T/RH, radiation, wind, rain as needed)",
      "status": "NOT_CONFIRMED_PURCHASED_CANDIDATE",
      "rationale": "One BME280 cannot observe two locations; weather API freshness/units/location cannot prove local hazards. Needed only if the real climate contract requires it.",
      "relevant_milestone": "F01/C02 (D6)",
      "classification": "UNCONFIRMED_ENGINEERING_ADDITION",
      "approved": false
    }
  ],
  "inventory_differences": [
    "No verified as-built inventory supplied; no assumed additions purchased",
    "Independent window-position feedback absent from confirmed BOM",
    "True CO2/radiation/outdoor measurements cannot be invented from present sensors"
  ],
  "verified_as_built_count": 0
}
```

```mermaid
flowchart LR
 Sensors[Reviewed sensor interfaces] --> Main[Main sensor/control board]
 Main --> Protection[Independent local protection]
 Protection --> Outputs[Reviewed pump relay and separate window mechanisms]
 Power[Qualified power/isolation design] -. unresolved wiring .-> Main
 Camera[Separate camera board] --> Buffer[Owned image buffer]
```
Conceptual relationships only: no pin/net/voltage assignment or energizing instruction.


## 06. Measurement acquisition, units, conversion, calibration and data validity

Acquire typed raw evidence with manual/driver revision and source instant. Decode only documented sensor registers, scaling and error/CRC rules; bind channels/profiles/methods server-side before consumer eligibility. Serialize only exact F01 reading fields; retain original observation time, finite numeric value/unit and quality/provenance claim. Missing values are omitted, not zero/healthy. Stale/conflicting samples do not gain freshness on receipt or republish. Do not equate MQ135 with CO2, lux with PPFD/DLI/Iglob, pulses with litres, floats with tank%, PWM with position, indoor with outdoor, or device NPK with laboratory evidence.

Accepted specification: [hardware/MEASUREMENT_BINDING_MATRIX.json](hardware/MEASUREMENT_BINDING_MATRIX.json).


### Channel implementation ledger

|Measurement|Hardware|Native representation/unit|Approved canonical conversion boundary|Physical binding|
|---|---|---|---|---|
|MEAS-temperature|HW-611|temperature °C; humidity %RH; pressure native device unit requires verified decode|temperature °C/humidity %/pressure hPa only if exact approved profile supports it|UNRESOLVED_NOT_ASSIGNED|
|MEAS-humidity|HW-611|temperature °C; humidity %RH; pressure native device unit requires verified decode|temperature °C/humidity %/pressure hPa only if exact approved profile supports it|UNRESOLVED_NOT_ASSIGNED|
|MEAS-pressure|HW-611|temperature °C; humidity %RH; pressure native device unit requires verified decode|temperature °C/humidity %/pressure hPa only if exact approved profile supports it|UNRESOLVED_NOT_ASSIGNED|
|MEAS-soil_moisture|HW-615|%VWC,°C,EC native unit,pH,device NPK mg/kg claims require exact method|Only profile-declared native/canonical units; generic ingress exact_units is not automatic EC conversion|UNRESOLVED_NOT_ASSIGNED|
|MEAS-soil_temperature|HW-615|%VWC,°C,EC native unit,pH,device NPK mg/kg claims require exact method|Only profile-declared native/canonical units; generic ingress exact_units is not automatic EC conversion|UNRESOLVED_NOT_ASSIGNED|
|MEAS-soil_ph|HW-615|%VWC,°C,EC native unit,pH,device NPK mg/kg claims require exact method|Only profile-declared native/canonical units; generic ingress exact_units is not automatic EC conversion|UNRESOLVED_NOT_ASSIGNED|
|MEAS-soil_ec|HW-615|%VWC,°C,EC native unit,pH,device NPK mg/kg claims require exact method|Only profile-declared native/canonical units; generic ingress exact_units is not automatic EC conversion|UNRESOLVED_NOT_ASSIGNED|
|MEAS-soil_nitrogen|HW-615|%VWC,°C,EC native unit,pH,device NPK mg/kg claims require exact method|Only profile-declared native/canonical units; generic ingress exact_units is not automatic EC conversion|UNRESOLVED_NOT_ASSIGNED|
|MEAS-soil_phosphorus|HW-615|%VWC,°C,EC native unit,pH,device NPK mg/kg claims require exact method|Only profile-declared native/canonical units; generic ingress exact_units is not automatic EC conversion|UNRESOLVED_NOT_ASSIGNED|
|MEAS-soil_potassium|HW-615|%VWC,°C,EC native unit,pH,device NPK mg/kg claims require exact method|Only profile-declared native/canonical units; generic ingress exact_units is not automatic EC conversion|UNRESOLVED_NOT_ASSIGNED|
|MEAS-illuminance|HW-616|lux|lux only; PPFD/DLI/Iglob require separately approved transformation|UNRESOLVED_NOT_ASSIGNED|
|MEAS-raw_adc|HW-614|count|raw only; never trueCO2|UNRESOLVED_NOT_ASSIGNED|
|MEAS-flow_pulses|HW-612|count|no litres/flow without approved K/reference/calibration/interval contract|UNRESOLVED_NOT_ASSIGNED|
|MEAS-float_low|HW-613|discrete logical states; F01 numeric value not JSONbool|numeric0/1 with approved switch binding only; tank percentage unsupported|UNRESOLVED_NOT_ASSIGNED|
|MEAS-float_high|HW-613|discrete logical states; F01 numeric value not JSONbool|numeric0/1 with approved switch binding only; tank percentage unsupported|UNRESOLVED_NOT_ASSIGNED|

Do not make a simulator channel ID into a physical binding. Required method/profile/version/calibration records are returned through the hardware templates; driver fixtures must be based on exact selected manuals.

## 07. Board, framework and toolchain selection requirements

The intended board identities do not establish final revision, pin availability or framework. Team must select and document exact boards, framework/compiler/library versions, flags, dependency locks and reproducible commands for both projects. Review boot straps, memory and ADC/Wi-Fi/bus conflicts against actual manuals. No compiler command, memory guarantee, camera resolution or driver version is invented here. Record alternatives/decision owner and block dependent functionality until resolved.

Accepted specification: [architecture/FIRMWARE_TOOLCHAIN_SELECTION.md](architecture/FIRMWARE_TOOLCHAIN_SELECTION.md).


## 08. Recommended project source layout

Use two independently built projects implementing the accepted module IDs rather than a third architecture. Group main modules M_CONFIG through M_HOST, camera C_CONFIG through C_DIAG, and common S_WIRE/S_CONFIG/S_STORAGE/S_TEST libraries without global device state. The module ledger below is the interface work breakdown, not pre-existing production files. Pin dependencies per build; keep fixtures/tests distinct from firmware source and production credentials outside the source tree.

Accepted specification: [architecture/FIRMWARE_MODULE_INTERFACES.md](architecture/FIRMWARE_MODULE_INTERFACES.md).


## 09. Main-node module responsibilities, interfaces, ownership and dependencies

Implement each main module in the ledger below. Initialize validated immutable configuration before drivers, establish qualified time/identity before time-sensitive work, and let M_SAFETY independently veto M_COMMAND/M_PUMP/M_WINDOWS. RawSample, MeasurementCandidate, ClockSnapshot and ControllerRequest are proposed internal interfaces, not new F01 fields. Error results must preserve unavailable/uncertain state rather than fabricate nominal observations. Unit tests belong with each module; integration tests exercise ownership boundaries.

Accepted specification: [architecture/MAIN_NODE_ARCHITECTURE.md](architecture/MAIN_NODE_ARCHITECTURE.md).


### M_CONFIG

Validate board/provisioning/binding configuration.

- Inputs: approved config and secure references. Outputs: immutable per-boot config snapshot.
- Owned state: config revision. Dependencies: S_CONFIG.
- Initialization/configuration prerequisite: HW-620 revision,approved pin map,profile/binding/credential references.
- Error handling: Unresolved pin/identity inhibits drivers/output enable.
- Test responsibility: missing config,revoked refs,revision mismatch tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_HAL

Bounded sensor HALs and raw frame evidence.

- Inputs: bus/ADC/pulse/switch events. Outputs: RawSample or DriverFault; never nominal replacement.
- Owned state: driver buffers; boot-scoped pulse counter. Dependencies: M_CONFIG.
- Initialization/configuration prerequisite: exact manuals/registers/scaling/address/polarity/driver timeouts.
- Error handling: Timeout invalidates sample; no arbitrary gas/light/volume conversion.
- Test responsibility: manual-based decode fixtures,timeouts,CRC,overflow/reboot fixtures.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_ACQUIRE

Schedule readings, mark quality/source instant.

- Inputs: RawSample and clock snapshot. Outputs: MeasurementCandidate or omitted channel+diagnostic.
- Owned state: per-channel last observation. Dependencies: M_HAL, M_TIME.
- Initialization/configuration prerequisite: approved independent acquisition budgets.
- Error handling: Missing omitted; stale time not refreshed; conflicting unknown.
- Test responsibility: missing/stale/invalid/conflict tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_TIME

Application UTC validity and monotonic deadlines.

- Inputs: approved sync and monotonic source. Outputs: ClockSnapshot{utc?,trust,uncertainty,monotonic}.
- Owned state: sync status. Dependencies: M_CONFIG.
- Initialization/configuration prerequisite: approved clock source and tolerance; unresolved until team approval.
- Error handling: No UTC -> no eligible time-sensitive publish/command; safety still runs.
- Test responsibility: clock loss,jump,rollback,deadline tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_WIRE

Complete strict F01 serializer/validator explicitV3.

- Inputs: bound measurement/receipt candidates. Outputs: complete envelope bytes + content and raw SHA256.
- Owned state: no authority state. Dependencies: S_WIRE, M_TIME.
- Initialization/configuration prerequisite: explicit protocol/deployment and current binding.
- Error handling: Refuse oversized/nonfinite/malformed/noncanonical input; no content-only send.
- Test responsibility: accepted CP02 portable vectors on chosen target.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_TRANSPORT

Separate MQTT/TLS connection/session and bounded communication.

- Inputs: complete bytes,approved CA/key refs. Outputs: delivery event/transport unknown; no physical completion.
- Owned state: MQTT connection/session-present; network queues. Dependencies: M_CONFIG, M_WIRE, M_PERSIST.
- Initialization/configuration prerequisite: approved own topics,MQTT literal/version,CA+hostname,backoff limits.
- Error handling: Disconnect no authority; unknown send is not retry-safe; no trusted-prefix publish.
- Test responsibility: TLS failure,QoS duplicate,reconnect/backpressure tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_COMMAND

Application command admission; no backend authority minting.

- Inputs: complete received command,clock/session,binding,execution journal. Outputs: EligibleCommand ticket or refusal.
- Owned state: no physical driver state. Dependencies: S_WIRE, M_TIME, M_PERSIST, M_SAFETY.
- Initialization/configuration prerequisite: approved final shared issuance/SC01–04 and TTL-01 gates.
- Error handling: Verify full wrapper,digest,target,resource,version,expiry,dedup; clock unknown or dependency open -> no live execution.
- Test responsibility: wrongtarget,expired,duplicate/conflict,reboot uncertainty tests; final state transitions CP04.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_PUMP

Pump resource controller interface only; CP04 owns detailed transitions.

- Inputs: EligibleCommand,local safety,current journal. Outputs: requested safe controller action+truthful state claim.
- Owned state: pump resource state; never shared with windows. Dependencies: M_COMMAND, M_SAFETY, M_PERSIST.
- Initialization/configuration prerequisite: reviewed physical output polarity/load/feedback and authorization.
- Error handling: Ineligible/uncertain never start/resume; cutoff via approved independent safety.
- Test responsibility: mock HAL expiry,powerloss/cutoff interface tests; no physical operation.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_WINDOWS

Separate a/b resource controllers, no implicit window.

- Inputs: EligibleCommand scoped to a/b,local feedback. Outputs: separate requested output+reported evidence.
- Owned state: two independent resource states. Dependencies: M_COMMAND, M_SAFETY, M_PERSIST.
- Initialization/configuration prerequisite: approved mechanism/limits/feedback; no guessed PWM angle.
- Error handling: Unknown physical position stays unknown; no fallback resource; no blind motion.
- Test responsibility: cross-resource,missing feedback,partial failure interfaces; transitions CP04.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_SAFETY

Independent local inhibit/cutoff and watchdog interface.

- Inputs: local hazard inputs,clock health,task health. Outputs: SafetyPermit or latched inhibit.
- Owned state: reviewed local interlock state. Dependencies: M_CONFIG.
- Initialization/configuration prerequisite: approved physical safety plan,independent cutoff,watchdog budgets.
- Error handling: Network not required for protection; unsafe/unavailable safety context inhibits; no universal actuator safe position assumed.
- Test responsibility: disconnect/watchdog/brownout/sensorfault mock fault-injection.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_PERSIST

Atomic integrity-checked identity/execution recovery storage.

- Inputs: config refs,boot/cursors,operation journal intents. Outputs: RecoveredState or ExplicitUncertainty.
- Owned state: main-only storage; no camera state. Dependencies: S_STORAGE.
- Initialization/configuration prerequisite: secure storage and wear policy; schema version.
- Error handling: Corrupt/ambiguous journal blocks execution; never resume on reboot.
- Test responsibility: write interruption,corruption,rollback/wear-budget tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_DIAG

Bounded indicators/diagnostics adapter; CP05 lifecycle pending.

- Inputs: fault/health events. Outputs: nonblocking indicator request and sanitized diagnostics.
- Owned state: bounded diagnostic ring. Dependencies: M_CONFIG.
- Initialization/configuration prerequisite: approved LED/buzzer pin/polarity; diagnostic rate limits.
- Error handling: No blocking sound/light loop; report failures; no sensitive data.
- Test responsibility: queuepressure/redaction/nonblocking tests; CP05 indicators not completed.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### M_HOST

Replace hardware with deterministic host adapters.

- Inputs: test vectors,synthetic input,clock/fault injection. Outputs: logs/assertions,never GPIO.
- Owned state: isolated test context. Dependencies: S_TEST, M_HAL.
- Initialization/configuration prerequisite: host-only target; outputs disconnected contract.
- Error handling: Cannot load production credentials or enable physical HAL.
- Test responsibility: isolation and fail-closed negative tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


## 10. Camera-node module responsibilities, interfaces, ownership and dependencies

Implement the nine camera modules with one owner per capture identity and buffer lease. C_CAPTURE/C_JPEG validate actual retained bytes and declared descriptor; C_UPLOAD keeps causal attempt/receipt history without inventing storage services. C_TRANSPORT uses only camera identity and bounded nonblocking queues. Boot reconstructs unresolved history without capturing or uploading again. Return decode failures, storage failures, cancellation and memory pressure evidence separately.

Accepted specification: [architecture/CAMERA_NODE_ARCHITECTURE.md](architecture/CAMERA_NODE_ARCHITECTURE.md).


### C_CONFIG

Independent camera provisioning and board config.

- Inputs: approved camera config. Outputs: immutable camera-only config.
- Owned state: camera identity/credential refs. Dependencies: S_CONFIG.
- Initialization/configuration prerequisite: HW-624 revision,camera pin/memory config; no guessed addresses.
- Error handling: Unresolved config no capture/connect.
- Test responsibility: missing/foreign identity config tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### C_HAL

Camera HAL with bounded buffer ownership.

- Inputs: locally permitted capture ticket. Outputs: owned JPEG buffer or camera fault.
- Owned state: capture buffer lease. Dependencies: C_CONFIG.
- Initialization/configuration prerequisite: approved actual board/PSRAM/driver/buffer budget.
- Error handling: Allocation/timeout fault frees buffer,never fake JPEG.
- Test responsibility: allocation/timeout/buffer lifecycle tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### C_TIME

Independent aware clock and monotonic deadlines.

- Inputs: approved clock synchronization. Outputs: ClockSnapshot.
- Owned state: camera-only clock trust. Dependencies: C_CONFIG.
- Initialization/configuration prerequisite: approved clock settings.
- Error handling: Unknown time inhibits time-sensitive capture eligibility.
- Test responsibility: clock loss/rollback tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### C_CAPTURE

Capture lifecycle interface; full contract CP05/G03 pending.

- Inputs: authenticated authorized future capture request. Outputs: CaptureTicket/status candidate.
- Owned state: bounded active capture identity. Dependencies: C_HAL, C_TIME, C_PERSIST.
- Initialization/configuration prerequisite: final G03 capture authority/lifecycle; CP05.
- Error handling: No live capture consumer invented; expired/duplicate/foreign request no capture.
- Test responsibility: host pending-adapter tests; no durableG03 claim.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### C_JPEG

JPEG byte length and exact bytes SHA256 metadata.

- Inputs: owned buffer and capture identity. Outputs: ImageDescriptor length/hash/type.
- Owned state: buffer lease until adapter releases. Dependencies: C_HAL, S_WIRE.
- Initialization/configuration prerequisite: approved byte cap from final consumer contract.
- Error handling: Invalid length/format/hash mismatch rejected; no buffer in diagnostics.
- Test responsibility: byte-hash/length/memory bound tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### C_UPLOAD

Future HTTPS upload adapter interface, NOT an endpoint.

- Inputs: ImageDescriptor + approved future upload grant. Outputs: pending/durable receipt claim/unavailable.
- Owned state: bounded transfer attempt. Dependencies: C_JPEG, C_TRANSPORT, C_PERSIST.
- Initialization/configuration prerequisite: G03 approved endpoint/auth/size/idempotency/receipt contract unresolved.
- Error handling: Blocked untilG03; buffer released on cancellation/expiry; transport success != durable receipt.
- Test responsibility: mock unavailable,expiry,duplicate/unknown upload tests; lifecycle CP05.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### C_TRANSPORT

Own TLS/MQTT identity,heartbeat and network supervision.

- Inputs: camera bytes/events. Outputs: transport classifications and heartbeat.
- Owned state: camera connection/queues/counters. Dependencies: C_CONFIG, C_TIME, S_WIRE.
- Initialization/configuration prerequisite: independent own certificate/node/topic/version.
- Error handling: No shared main credentials/counters; no actuator path; bounded reconnect.
- Test responsibility: camera identity/reconnect/redaction tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### C_PERSIST

Camera recovery references and capture uncertainty.

- Inputs: camera config/session/capture journal metadata. Outputs: RecoveredState with no assumed upload success.
- Owned state: camera-only secure references and bounded journal. Dependencies: S_STORAGE.
- Initialization/configuration prerequisite: schema/atomic/wear/integrity policy.
- Error handling: Unknown receipt stays unresolved; no resume/upload success by restart.
- Test responsibility: powerloss/corrupt/unresolved attempt tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### C_DIAG

Camera heartbeat diagnostics; no actuator/indicator lifecycle ownership.

- Inputs: camera errors/health. Outputs: sanitized bounded diagnostics.
- Owned state: diagnostic ring. Dependencies: C_CONFIG.
- Initialization/configuration prerequisite: rate/budget/redaction settings.
- Error handling: Never persist JPEG/keys in diagnostics.
- Test responsibility: redaction/backpressure tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


## 11. Shared firmware modules

S_WIRE supplies exact parsing/canonicalization primitives; S_CONFIG supplies validation helpers, not shared secrets; S_STORAGE supplies explicit namespaced persistence interfaces, not an exactly-once claim; S_TEST supplies repeatable fixtures. Single ownership and explicit lifetime apply to buffers and configuration snapshots. No shared singleton may couple main/camera journals, credentials or counters. Follow the exact four ledger entries below.

Accepted specification: [architecture/FIRMWARE_MODULE_RESPONSIBILITY_MATRIX.json](architecture/FIRMWARE_MODULE_RESPONSIBILITY_MATRIX.json).


### S_WIRE

Pure F01 models/strict parse/JCS/SHA helpers.

- Inputs: raw bytes or typed candidate. Outputs: validated claim or refusal.
- Owned state: none. Dependencies: none declared.
- Initialization/configuration prerequisite: explicit caller protocol and deployment.
- Error handling: No authority grant from parse success; no payload downgrade.
- Test responsibility: CP02 portable vectors on each toolchain.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### S_CONFIG

Pure config contracts; no identity storage.

- Inputs: config reference document. Outputs: validated immutable config or unresolved errors.
- Owned state: none. Dependencies: none declared.
- Initialization/configuration prerequisite: schema/approved references.
- Error handling: No credentials copied/shared; unresolved placeholders refused.
- Test responsibility: template schema/negative tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### S_STORAGE

Abstract atomic secure-storage interface, no global mutable instance.

- Inputs: namespaced device-owned records. Outputs: integrity/commit status.
- Owned state: none shared between devices. Dependencies: none declared.
- Initialization/configuration prerequisite: approved secure provider and journal integrity design.
- Error handling: Corruption explicit; secrets never plaintext examples.
- Test responsibility: fault-injection adapter tests.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


### S_TEST

Pure deterministic host test adapters.

- Inputs: fixtures/clock/fault events. Outputs: assertions and logs.
- Owned state: per-test isolated state. Dependencies: none declared.
- Initialization/configuration prerequisite: no physical backend.
- Error handling: Cannot connect to production or load keys.
- Test responsibility: isolation/negative controls.
- Qualification: PROPOSED_TEAM_IMPLEMENTATION_NOT_TARGET_CODE.


## 12. Device identity, enrollment, boot/session identity and credential lifecycle

Provision identity by approved out-of-band owner process; no enrollment endpoint is specified. Validate node/credential/binding scope using server authority; payload node_id, client ID or certificate subject alone is insufficient. Same-boot reconnect preserves boot/counters and does not independently authorize a new application session. Actual reboot changes boot identity; stream sequence continuity is independent per node/boot/stream. Revocation/rotation requires approved mapping and session/binding refresh. Unknown clock or revoked scope blocks time-sensitive commands.

Accepted specification: [contracts/IDENTITY_ENROLLMENT_AND_SESSION_CONTRACT.md](contracts/IDENTITY_ENROLLMENT_AND_SESSION_CONTRACT.md).


## 13. MQTT/TLS transport and topic contracts

Accepted host patterns are agrisense/up/{node} and agrisense/down/{node}; f04/trusted/{original_source_topic} is broker-plugin-only, never device publication. These are host contract patterns, not deployed ACL approval. Require approved endpoint, mutual TLS and CA/hostname verification; no hostname or credential is supplied. Preserve no-retain command policy. QoS/PUBACK cannot imply application ACK, execution, durable receipt or exactly-once actuation. Apply approved bounded reconnect/backpressure without blocking safety.

Accepted specification: [contracts/MQTT_TLS_AND_TRANSPORT_PROFILE.md](contracts/MQTT_TLS_AND_TRANSPORT_PROFILE.md).


## 14. Message schemas, strict parsing, canonicalization and digest computation

Configure f01-msg/3.0 explicitly; never select a protocol from untrusted payload. Envelope exactly session_id/content/sha256; content has protocol_version, mode, environment, node_id, boot_id, direction, stream, sequence, event_id, kind, binding_revision, sent_at, body. No extras. Digest is lowercase SHA256 of RFC8785 canonical UTF-8 content; session_id is outside that hash. Strict raw validation precedes any reserialization: reject malformed UTF-8, duplicate keys at every level, nonfinite/unsafe numbers, lone surrogates and invalid timestamps. Maximum raw boundary is 65536 bytes; integer safe range is <=2^53-1, booleans are not numbers. JCS uses UTF16 key ordering and no Unicode normalization. Digest is not authentication.

Accepted specification: [contracts/WIRE_MESSAGE_CONTRACT_REFERENCE.md](contracts/WIRE_MESSAGE_CONTRACT_REFERENCE.md).


## 15. Telemetry lifecycle, freshness and failure handling

Acquisition produces observation evidence, not a model feature by default. Bind physical channel/method/profile/revision, encode the exact telemetry body and publish through the node’s own stream identity. Retain source observed_at; receipt time is distinct. F01 establishes structure only, F02 durable replay currently covers telemetry and heartbeat, and each consumer owns freshness/model eligibility. Missing driver/frame/clock evidence yields omission or explicit diagnostic, never invented samples. Consumer windows are not MCU sampling schedules.

Accepted specification: [hardware/MEASUREMENT_BINDING_MATRIX.json](hardware/MEASUREMENT_BINDING_MATRIX.json).


## 16. Backend-authorized command lifecycle

Treat structural validation, authenticated principal, current recipient/binding, agricultural authority, shared contract gates, local safety, persistence identity and final expiry check as separate gates. Bind command_id/operation_id/version/resource/content digest before abstract handoff. Revalidate immediately before output request. Refuse wrong identity/resource/version or unresolved scope; ACK is a receipt claim, result is an outcome claim, neither proves independent delivery. SC01–SC04 remain pending for final live acceptance.

Accepted specification: [safety/COMMAND_ADMISSION_CONTRACT.md](safety/COMMAND_ADMISSION_CONTRACT.md).


## 17. Pump control and independent protection

Pump run/stop intent is resource/operation scoped. Independent protection must remain effective without network, trusted clock, journal write success or a new stop command. Retain a protection latch and original unresolved obligation through recovery; an invalid/stale stop cannot suppress protection. Simulated HAL requests are not relay/pump activity. Pump reported state and flow pulse counts do not establish litres or agronomic delivery; actual calibrated independent water evidence is a separate contract.

Accepted specification: [safety/PUMP_STATE_MACHINE.md](safety/PUMP_STATE_MACHINE.md).

```mermaid
stateDiagram-v2
 [*] --> Inhibited
 Inhibited --> Reserved: explicit eligible synthetic admission
 Reserved --> HandoffClaim: final safety/time/storage recheck
 Reserved --> Uncertain: missing evidence or restart
 HandoffClaim --> Uncertain: unresolved outcome
 Uncertain --> Inhibited: separately approved reconciliation, never blind replay
```
Conceptual internal states, not new wire enums; exact accepted transition tables govern. Reconciliation arrows denote future separately approved decisions, not an implemented fault-clear or automatic-release API.


## 18. Window A/B independent resource control

Keep A/B identity, desired state, observed position, deadlines, obligations and inhibits separate. Do not reuse a pump operation ID or bind the wrong vent. Desired state/PWM does not prove observed position. Protection of A must not mutate B’s state, and no recovery may blindly replay movement. There is no universally safe closure direction; exact mechanism, travel/obstruction feedback, load and safe-state review are outstanding hardware prerequisites.

Accepted specification: [safety/WINDOW_STATE_MACHINES.md](safety/WINDOW_STATE_MACHINES.md).


## 19. Local safety state machines

Implement accepted transition tables as the development oracle, not a new physical policy. Startup is inhibited; unresolved boot/history causes uncertainty/protection. Only currently eligible operations may reserve and hand off. Local fault/protection wins over network/admission/result/indicator updates. Missing or invalid context remains unavailable, not a permissive default. No test fixture threshold, actuator travel value or safe electrical polarity is production-qualified.

Accepted specification: [safety/LOCAL_SAFETY_REQUIREMENTS.md](safety/LOCAL_SAFETY_REQUIREMENTS.md).


## 20. Execution identity, deduplication, restart and unresolved recovery

Journal immutable identity before handoff. Same identity/content is duplicate-no-output; changed content under the same identity is conflict. Journal/ACK/QoS alone does not guarantee exactly-once physical execution. On explicit recovery use existing journal and qualified clock, preserve original obligations and never replay uncertain activity. The accepted CP06 host facade issues generation-bound OperationalHandle and MappedOperation; restart retires the old generation before boot, stale methods/receipts/operations fail before the model, and failure leaves no active old owner. Snapshots are detached diagnostics; bounded fixture views are not firmware APIs.

Accepted specification: [conformance/integration_reference/bridge.py](conformance/integration_reference/bridge.py).


## 21. Camera request, capture, validation, image transfer and receipt lifecycle

Strict V3 capture_request maps only with explicit synthetic missing credential/resource semantics; it is not camera authorization. Accepted positive host camera frame explicitly derives boot/session and recomputes digest; the original fixture is never silently aliased. Reserve identity, recheck eligibility before capture, validate JPEG bytes/format/decode/size/hash against actual descriptor and own buffer lease. Capture is not upload; upload handoff/indeterminate/refusal are distinct. Persist causal attempt phases before handoff and recheck immediately before send. Definite refusal survives reconnect/boot; contradictory receipt requires reconciliation and never yellow success. G03 durable bytes, storage and inference admission remain pending.

Accepted specification: [camera/IMAGE_VALIDATION_AND_TRANSFER_REQUIREMENTS.md](camera/IMAGE_VALIDATION_AND_TRANSFER_REQUIREMENTS.md).

```mermaid
stateDiagram-v2
 [*] --> READY: clean synthetic recovery only (CAM-T01)
 READY --> RESERVED: eligible identity/authority/expiry/capacity (CAM-T02)
 RESERVED --> CAPTURING: permission and owned-buffer recheck (CAM-T04)
 CAPTURING --> UPLOAD_PENDING: validated image bytes/hash/length/decoder result (CAM-T05)
 CAPTURING --> FAILED: invalid capture or metadata (CAM-T06)
 UPLOAD_PENDING --> UPLOADING: persisted attempt and final eligibility rechecks (CAM-T07)
 UPLOADING --> AWAITING_RECEIPT: synthetic transfer handoff (CAM-T08)
 UPLOADING --> REFUSED: definitely no handoff (CAM-T09)
 UPLOADING --> UNCERTAIN: possible handoff, no automatic retry (CAM-T10)
 AWAITING_RECEIPT --> DURABLE_CLAIM: exact correlated trusted timely receipt (CAM-T11)
 UNCERTAIN --> DURABLE_CLAIM: retained eligible attempt and qualified time (CAM-T11)
 AWAITING_RECEIPT --> UNCERTAIN: lost network/time or unresolved recovery (CAM-T13/T15)
```
Conceptual internal states from [the accepted camera transition table](camera/CAMERA_TRANSITION_TABLE.json), not wire enums or production APIs. Request eligibility is distinct from capture reservation; a validated captured image is distinct from a transfer attempt. DURABLE_CLAIM denotes the accepted synthetic correlated receipt claim, not independently observed storage or inference. CAM-T03 invalid admission does not reserve. CAM-T12 conflicts never repeat notification. CAM-T14 valid expiry releases the owned buffer and retains metadata; it is not a receipt. CAM-T15 recovery retains definite refusal or terminal claims, makes other unresolved boundaries uncertain, and defaults the recovery clock to unqualified: lost RAM buffers are not success and no capture/upload replay is permitted. CAM-T16 retries require an explicit synthetic grant, attempt budget, unchanged identity and eligibility; uncertainty is not definite refusal. No diagram arrow authorizes real capture, upload or recovery actuation.


## 22. Indicator and buzzer behavior

Priority: unresolved critical → RED_CRITICAL with audible request unless muted; fault/inhibit/unknown/stale context → RED_UNAVAILABLE; otherwise eligible correlated durable receipt → one-shot YELLOW_NOTICE; otherwise explicitly fresh required health → GREEN_HEALTHY. Mute is not fault resolution. Capture/network success cannot trigger yellow. Accepted plan mentions a nonblocking two-second notice; synthetic tests use ticks and do not calibrate hardware timing. Main M_DIAG owns local indications; camera receipt metadata cannot clear main safety or command an actuator. Electrical drive/polarity remains unresolved.

Accepted specification: [indicators/LOCAL_INDICATOR_AND_BUZZER_CONTRACT.md](indicators/LOCAL_INDICATOR_AND_BUZZER_CONTRACT.md).


## 23. Time, expiry, network-loss, fault and recovery boundaries

Use qualified aware UTC for wire instants and monotonic local deadlines under approved uncertainty policy. Timestamp syntax is not freshness. Device-side absolute expiry remains mandatory despite supplementary TTL-01 acceptance; remaining transport TTL cannot extend authorization. Rollback/unknown time invalidates eligibility and cannot renew expired captures/health/notice. Retain independent camera/indicator time-floor evidence; real crash-safe time persistence is not supplied. Network loss cannot clear protection/refusal or cause blind retries.

Accepted specification: [architecture/STARTUP_SHUTDOWN_AND_FAULT_BOUNDARIES.md](architecture/STARTUP_SHUTDOWN_AND_FAULT_BOUNDARIES.md).


## 24. Scheduling, bounded buffers, watchdog and resource ownership

Assign one owner per bus, resource and buffer lease. Bound queues, capture buffers, retries and history using measured target constraints, not host fixture budgets. Queue overflow refuses work before action, or marks uncertainty after possible handoff. Never block acquisition/protection for MQTT, upload, blinking, buzzer or logs. Release leases once on cancel/error and driver locks on deadline. Watchdog health must reflect actual task progress; return stack/heap/queue high-water and measured latency evidence. No priority, period or memory guarantee is approved here.

Accepted specification: [architecture/TASK_SCHEDULING_AND_RESOURCE_OWNERSHIP.md](architecture/TASK_SCHEDULING_AND_RESOURCE_OWNERSHIP.md).


## 25. Configuration, secrets and diagnostic logging

Start from null/unresolved placeholders in accepted examples, not production credentials. Refuse unresolved identity/pin/profile/endpoint values. Provision secrets outside source control and exclude certificates’ private keys, tokens, JPEG buffers and unredacted principal data from logs. Use bounded diagnostic codes, module/correlation IDs and time-trust markers. Configuration revisions are immutable during an operation; changing context cannot silently replace active obligations. Team must return sanitized logs and unresolved defect reports.

Accepted specification: [config/README.md](config/README.md).


## 26. Integration sequences and practical worked development examples

Use the eight finite sequences below and unchanged valid raw vectors. First verify raw size/SHA256, configure protocol/deployment, strictly validate, then distinguish mapping and admission. A pump vector with explicit synthetic authority false must produce refusal and zero abstract handoffs. A duplicate through the same initialized session produces no second handoff; restarting retires old handles and requires remapping. A handed camera upload plus correctly correlated synthetic receipt is a durable claim only; refusal plus late receipt remains contradictory. These are host development examples, not actual delivery/storage/inference.

Accepted specification: [conformance/CP06_SYNTHETIC_END_TO_END_SEQUENCES.json](conformance/CP06_SYNTHETIC_END_TO_END_SEQUENCES.json).


### Main startup / telemetry
```mermaid
sequenceDiagram
 participant A as Main
 participant B as Acquisition
 A->>B: validated config and identity
 B-->>A: truthful source observations
```


### Command / local admission
```mermaid
sequenceDiagram
 participant A as Backend
 participant B as Main
 A->>B: structurally valid command claim
 B-->>A: independent authority/safety/time/journal checks
```


### Pump refusal / protection
```mermaid
sequenceDiagram
 participant A as Safety
 participant B as Pump abstraction
 A->>B: local inhibit independent of transport
 B-->>A: protection request, not delivered water
```


### Window A/B
```mermaid
sequenceDiagram
 participant A as Admission
 participant B as A/B owners
 A->>B: resource-scoped eligible intent
 B-->>A: independent obligations, no position inference
```


### Camera capture
```mermaid
sequenceDiagram
 participant A as Request
 participant B as Capture
 A->>B: camera-owned identity and context
 B-->>A: validate retained synthetic bytes
```


### Transfer / receipt
```mermaid
sequenceDiagram
 participant A as Upload
 participant B as Receipt
 A->>B: causal handed/indeterminate attempt
 B-->>A: exact byte correlation; no inference claim
```


### Indicator priority
```mermaid
sequenceDiagram
 participant A as Fault owner
 participant B as Indicator
 A->>B: critical or unavailable state
 B-->>A: red dominates receipt/health; mute not resolution
```


### Network / restart
```mermaid
sequenceDiagram
 participant A as Session
 participant B as Current owner
 A->>B: retire previous generation before recovery
 B-->>A: preserve journal/clock; stale calls rejected
```


### Worked original wire examples

These ten V3 examples were actually validated with the pinned BASE F01 parser and RFC8785 0.1.4 for this handoff. Read the unchanged `.wire` file in binary mode: the file, not a copied documentation rendering, is the byte authority. Original fixture timestamps are synthetic and do not grant current execution eligibility. No example was sent to a backend or device.

|Kind|Exact packaged raw file|Body field names (exact fixture)|Canonical content SHA256|
|---|---|---|---|
|command|[v3-command_window_a](vectors/valid/v3-command_window_a.wire)|command_id, operation_id, operation_version, resource_type, resource_key, intent, expires_at, parameters|`7ad0f557eec64ae863d07fd6fa9aaaf0fc15378584729354218b566d6687f142`|
|ack|[v3-ack](vectors/valid/v3-ack.wire)|command_id, command_sha256, status|`a7f702400cd78d2a5bbae7a9302ff295db490410d88a5e9b858ad2305fe87f6b`|
|result|[v3-result](vectors/valid/v3-result.wire)|command_id, command_sha256, resource_type, resource_key, outcome, observed_at, evidence, result_kind|`36c7a575bc9faf623b55d7575ab648b06520150f5b8af1026a6a7e0e219685e0`|
|capture_request|[v3-capture_request](vectors/valid/v3-capture_request.wire)|capture_id, expires_at|`4fdad5af9903890d1f21f95ab2dd2f2c3ab6a87ae2b894cfbb0f2fa0b4af6285`|
|capture_status|[v3-capture_status](vectors/valid/v3-capture_status.wire)|capture_id, status|`c038b27c27792e6788ad740897efbe689af4c0b7330ac871810ad79dcb9b3869`|
|image_upload|[v3-image_upload](vectors/valid/v3-image_upload.wire)|capture_id, media_type, byte_length, bytes_sha256|`f5f721f3c84a87c597a241ed1f313afc86eab8add7b4ef232081c05440323069`|
|image_receipt|[v3-image_receipt](vectors/valid/v3-image_receipt.wire)|capture_id, receipt_id, media_type, byte_length, bytes_sha256, status|`09992b2bb3e24cb32a809259ef42bbef7184610b9ea2fa8740b9b82cde80498e`|
|telemetry|[v3-telemetry](vectors/valid/v3-telemetry.wire)|readings|`1268ab89aeff9908833eb35dcb4f8c328e1cbb078d4f0ab270be269f02995f84`|
|heartbeat|[v3-heartbeat](vectors/valid/v3-heartbeat.wire)|status, firmware_version|`f5c5a368c8f780588d34649ec37cfd371df49d1bbf5282f2517206761b72e915`|
|operation_evidence|[v3-operation_evidence](vectors/valid/v3-operation_evidence.wire)|operation_id, operation_version, resource_type, resource_key, observed_at, evidence|`c74584c64a7b8c85ea7e9c76932916f873f60d57c4c0cf3420ee4d7d866f32bf`|

For each: preserve raw size/hash; choose the configured V3 protocol/deployment; reject raw boundary errors; canonicalize only validated content; compare digest; then independently require enrollment/current binding, consuming contract admission, agricultural authority, local safety, expiry and journal state. The operation_evidence example is still a claim pending SC04 consuming integration; image_upload/image_receipt examples are metadata, not proof of bytes or storage. Capture request lacks the synthetic bridge’s credential/resource sidecar semantics. Never add those as new wire fields.

### Three readable raw fixture renderings

The files remain authoritative for exact bytes and hashes; fences are documentation delimiters, not part of the payload. Values are simulation-only and do not establish fresh expiry, credential authority or real evidence.

**command — vectors/valid/v3-command_window_a.wire**
```json
{"session_id": "session-1", "content": {"protocol_version": "f01-msg/3.0", "mode": "simulation", "environment": "lab-sim", "node_id": "sim-main-1", "boot_id": "boot-1", "direction": "down", "stream": "command", "sequence": 2, "event_id": "evt-sim-main-1-command-2", "kind": "command", "binding_revision": 3, "sent_at": "2026-01-02T10:00:00Z", "body": {"command_id": "sim-c-a", "operation_id": "sim-op-sim-c-a", "operation_version": 1, "resource_type": "window", "resource_key": "vent_v1:[\"demo-farm\",\"demo-plot\",\"a\"]", "intent": "set_state", "expires_at": "2026-01-02T10:01:00Z", "parameters": {"desired_state": "open"}}}, "sha256": "7ad0f557eec64ae863d07fd6fa9aaaf0fc15378584729354218b566d6687f142"}
```

**capture_request — vectors/valid/v3-capture_request.wire**
```json
{"session_id": "session-1", "content": {"protocol_version": "f01-msg/3.0", "mode": "simulation", "environment": "lab-sim", "node_id": "sim-camera-1", "boot_id": "boot-1", "direction": "down", "stream": "capture_request", "sequence": 1, "event_id": "evt-sim-camera-1-capture_request-1", "kind": "capture_request", "binding_revision": 3, "sent_at": "2026-01-02T10:00:00Z", "body": {"capture_id": "sim-cap-1", "expires_at": "2026-01-02T10:01:00Z"}}, "sha256": "4fdad5af9903890d1f21f95ab2dd2f2c3ab6a87ae2b894cfbb0f2fa0b4af6285"}
```

**operation_evidence — vectors/valid/v3-operation_evidence.wire**
```json
{"session_id": "session-1", "content": {"protocol_version": "f01-msg/3.0", "mode": "simulation", "environment": "lab-sim", "node_id": "sim-main-1", "boot_id": "boot-1", "direction": "up", "stream": "operation_evidence", "sequence": 1, "event_id": "evt-operation-evidence-1", "kind": "operation_evidence", "binding_revision": 3, "sent_at": "2026-01-02T10:00:30Z", "body": {"operation_id": "sim-op-sim-c-p", "operation_version": 3, "resource_type": "pump", "resource_key": "v1:[\"demo-farm\",\"demo-plot\"]", "observed_at": "2026-01-02T10:00:30Z", "evidence": {"source": "synthetic_fixture", "quality": "unknown", "delivered_ml": 25, "flow_ml_per_min": 100, "evidence_timestamp": "2026-01-02T10:00:30Z", "calibration_provenance": "synthetic_fixture", "synthetic": true, "execution_duration_s": 15}}}, "sha256": "c74584c64a7b8c85ea7e9c76932916f873f60d57c4c0cf3420ee4d7d866f32bf"}
```

## 27. Host development verification

PATH A runs the portable stdlib verifier from any extracted package; it checks integrity, coverage, references, templates and pending gates only. It is not the accepted 91-check suite. PATH B runs accepted tools from the original repository layout with BASE/accepted/history objects and RFC8785==0.1.4. Separate accepted populations: Arena91/17 mutation/11 supplementary CLI; Central20 additional assertions, isolated5 passed/86 blocked/0 failed exit2. Do not sum these or label missing prerequisites passes.

Accepted specification: [TEAM_VERIFICATION_AND_RECOVERY_GUIDE.md](TEAM_VERIFICATION_AND_RECOVERY_GUIDE.md).


## 28. Target build and wire conformance plan

For each separate project record exact source/tree, board/framework/compiler/flags/lock/commands and output hashes before target tests. Execute original raw vectors and the separate JCS probe on the actual parser/library, recording layers/categories/canonical bytes/digest and logs. Memory/timing/watchdog/recovery values must be measured. Host pass or a successful compiler invocation does not qualify target behavior. No build/flash command can be prescribed without actual team project/toolchain decisions.

Accepted specification: [conformance/CP06_TARGET_COMPILER_AND_DEVICE_TEST_PLAN.md](conformance/CP06_TARGET_COMPILER_AND_DEVICE_TEST_PLAN.md).


## 29. Staged backend integration plan

Future order: HOST_CONFORMANCE → TARGET_BUILD → TARGET_VECTOR_EXECUTION → DISCONNECTED_OUTPUT_BENCH → APPROVED_STAGED_INTEROPERABILITY → QUALIFIED_PHYSICAL_COMMISSIONING. This is a dependency order, not permission. Shared owners must supply final exact accepted source/schema/runtime/identity and approved staged environment. Observe wrappers/TTL/absolute expiry/receipt/outcome/water evidence separately with sanitized logs. No live service or endpoint is supplied by this package.

Accepted specification: [conformance/CP06_STAGED_BACKEND_INTEROPERABILITY_PLAN.md](conformance/CP06_STAGED_BACKEND_INTEROPERABILITY_PLAN.md).


## 30. Electrical/mechanical and physical qualification gates

All actual M4-A01–05, M4-C01–06 and M5.01–05 obligations are listed below with exact owner/deliverable/requirements. Resolve as-built schematic, isolation/loads/power, safe output states, feedback/travel/cutoff and calibration before any authorized bench/physical activity. No relay state, host model quality flag or camera receipt substitutes for qualified physical evidence. Return signed scoped reviews and measurements only when authorized, not filled-in success templates.

Accepted specification: [architecture/HARDWARE_AND_FIRMWARE_GATE_REGISTER.json](architecture/HARDWARE_AND_FIRMWARE_GATE_REGISTER.json).

|Gate|Owner|Required deliverable|Evidence / prerequisite|
|---|---|---|---|
|M4-A01|External embedded team|Board/pin/power/wiring/feedback review|Exact team source/build artifacts; Qualified review and actual targeted evidence; Approved exact board and relevant shared contracts|
|M4-A02|External embedded team|Driver/calibration/binding package|Exact team source/build artifacts; Qualified review and actual targeted evidence; Approved exact board and relevant shared contracts|
|M4-A03|External embedded team|Local safety/watchdog/state machine source and tests|Exact team source/build artifacts; Qualified review and actual targeted evidence; Approved exact board and relevant shared contracts|
|M4-A04|External embedded team|Camera capture/upload/retry/heartbeat package|Exact team source/build artifacts; Qualified review and actual targeted evidence; Approved exact board and relevant shared contracts|
|M4-A05|External embedded team|Compiled packages and safe flashing/provisioning checklist|Exact team source/build artifacts; Qualified review and actual targeted evidence; Approved exact board and relevant shared contracts|
|M4-C01|Team/owner/qualified hardware specialist|Actual Safe bench power/logic, separate main/camera boot, exact board wiring and provisioning with outputs disconnected/default disabled; reviewed electrical limits and qualified team|Independent measured/signed commissioning record; Exact firmware/config/calibration and physical test evidence; M4-A relevant gates; Specific safe bench and physical authorization|
|M4-C02|Team/owner/qualified hardware specialist|Actual Actual sensors, register/method/units/polarity, flow calibration, scope/timestamps/quality and feature compatibility, no invented quantities; dry/no-water interlock|Independent measured/signed commissioning record; Exact firmware/config/calibration and physical test evidence; M4-A relevant gates; Specific safe bench and physical authorization|
|M4-C03|Team/owner/qualified hardware specialist|Actual Independent labeled color camera images, lighting/framing/focus, real capture/upload/inference, model limitations and abstention; no held-out tuning|Independent measured/signed commissioning record; Exact firmware/config/calibration and physical test evidence; M4-A relevant gates; Specific safe bench and physical authorization|
|M4-C04|Team/owner/qualified hardware specialist|Actual Supervised bounded pump/load test, local cutoff and measured volume, flow/dry tank faults; each window separately, end limits/mechanical evidence, independent position, partial failure and power/disconnect stop evidence|Independent measured/signed commissioning record; Exact firmware/config/calibration and physical test evidence; M4-A relevant gates; Specific safe bench and physical authorization|
|M4-C05|Team/owner/qualified hardware specialist|Actual Authenticated physical transport and app read-only first; one actuator at a time only after specific approved safety gates; actual command/receipt/result and independent local protection during backend outage|Independent measured/signed commissioning record; Exact firmware/config/calibration and physical test evidence; M4-A relevant gates; Specific safe bench and physical authorization|
|M4-C06|Team/owner/qualified hardware specialist|Actual Integrated prototype acceptance, all applicable journeys, camera, faults/alerts, safe control, restart/recovery and owner/independent/hardware specialist evidence|Independent measured/signed commissioning record; Exact firmware/config/calibration and physical test evidence; M4-A relevant gates; Specific safe bench and physical authorization|
|5.01|Owner/release team; embedded team returns target artifacts|Reproducible supported clean install, lock and artifact hashes, native libraries, actual real inference/full tests, Windows/Linux integrity where supported, versioned release packages|Software delivery proof separately from Exact firmware/client release builds and target compatibility; Applicable SW and FULL integration gates|
|5.02|Owner/release team; embedded team returns target artifacts|Approved local/LAN/hosted deployment, secure auth/TLS/ACL, secrets/provisioning, scoped storage, backup/restore, worker monitoring/restart, staging accessibility|Software delivery proof separately from Actual reachability/auth from ESP32 and Flutter, commissioned deployment safeguards; Applicable SW and FULL integration gates|
|5.03|Owner/release team; embedded team returns target artifacts|J1–J6, simulated IoT and faults, replacement/rollback, long-run/restart, actual backend performance logs, GUI and REST contract tests|Software delivery proof separately from Real devices/app, safe approved physical operations, real feedback and measured results; Applicable SW and FULL integration gates|
|5.04|Owner/release team; embedded team returns target artifacts|Install/config/runbook, architecture/ERD/API, inventory, demo instructions, evidence matrix, limits and actual metrics|Software delivery proof separately from Final real integration evidence and dissertation (no unverified claims); Applicable SW and FULL integration gates|
|5.05|Owner/release team; embedded team returns target artifacts|Exact backend integration candidate manifest and independent review; owner decides bounded readiness|Software delivery proof separately from Final owner release/merge/tag/deployment decision on full verified prototype; Applicable SW and FULL integration gates|


## 31. Team implementation milestones

Execute the T00–T11 roadmap with explicit dependencies and reviewable return artifacts. T00–T09 describe development preparation and conformance obligations; actual target/device steps still require the relevant source/toolchain/authorization gates. T10/T11 are preparation for later owner/shared/qualified stages, not permission to connect or energize. Review one module boundary at a time, preserve reproductions and record unresolved defects rather than changing accepted contracts silently.

Accepted specification: [TEAM_IMPLEMENTATION_ROADMAP.md](TEAM_IMPLEMENTATION_ROADMAP.md).


## 32. Team return deliverables and acceptance checklist

Return both complete source projects, exact revisions/build instructions/locks, board/toolchain/binary identities, as-built pin/bus/wiring review, calibration, wire-vector results, safety/recovery/camera/indicator tests, measured resource/timing records, sanitized diagnostics and unresolved defects. Fill null templates with actual evidence only; unexecuted steps remain NOT_EXECUTED or BLOCKED. Independent reviewers accept scoped evidence; team self-report is not final commissioning or shared-contract acceptance.

Accepted specification: [team_delivery/TEAM_RETURN_GUIDE.md](team_delivery/TEAM_RETURN_GUIDE.md).


## 33. Outstanding shared dependencies and owner/team decisions

Use the single capability table below and OPEN_DECISIONS_REGISTER.json. SC01–04, final shared contract issuance, canonical runtime and G03/G04/F05 remain pending. TTL-01 accepted scope is supplementary, not full interoperability. Team decides exact build/as-built profiles under qualified review; owners authorize later device/live/physical tests. CP07 handoff completion cannot freeze contracts or approve deployment.

Accepted specification: [OPEN_DECISIONS_REGISTER.json](OPEN_DECISIONS_REGISTER.json).

|Can develop now|Can test safely now|Team decisions|General Central|Owner authorization|Qualified review|
|---|---|---|---|---|---|
|Separate source projects, inert modules, strict parsers|Portable integrity, host fixtures without outputs|Exact board/toolchain/manual/profile/limits|SC01–04, final shared issuance/runtime, G03/G04/F05|Any later device, staged live or commissioning stage|As-built circuit/load/power/mechanism/cutoff/calibration|


## 34. Troubleshooting and recovery

Manifest missing/changed/unexpected file: retain the failed check and obtain an exact package; never edit hashes to conceal tampering. Invalid raw/JCS: compare original bytes before decoding and select explicit protocol. Missing Git/history/RFC: PATH B is BLOCKED; use PATH A only for its stated integrity scope. Stale handle: discard it, use explicit current recovery and remap; never revive a retired generation. Storage/clock/refusal uncertainty: inhibit, preserve journal/diagnostics and request approved reconciliation; no blind resume. Hardware discrepancy: stop before outputs and route to qualified review.

Accepted specification: [TEAM_VERIFICATION_AND_RECOVERY_GUIDE.md](TEAM_VERIFICATION_AND_RECOVERY_GUIDE.md).


## 35. Complete source/reference index

ACCEPTED_SOURCE_INDEX.json records all 397 immutable accepted-entry files with exact subject/blob/size/SHA256. SOURCE_TO_PACKAGE_MAPPING.json records every packaged byte source and destination; contracts and accepted source files remain verbatim, including historical qualifications. Those supporting documents may mention earlier phase status; the six independent acceptance records and current pending table govern scope. Full historical research stays in the official repository. Optional repository-backed testing needs the full original layout, not merely relocated source files in this ZIP.

Accepted specification: [ACCEPTED_SOURCE_INDEX.json](ACCEPTED_SOURCE_INDEX.json).
