# AgriSense AI V1 — Hardware V3.1 Backend Alignment

**Date:** 17 December 2026 (Africa/Cairo)  
**Authority:** latest owner-supplied hardware list in the project conversation.  
**Status:** `OWNER_SCOPE_RECORDED / BACKEND_IMPORT_PENDING / PHYSICAL_QUALIFICATION_PENDING`  
**Audience:** successor General Central, Arena and Embedded team.

This is an additive change request and source audit, not a production configuration or an accepted software patch. Use `AgriSense_Owner_Hardware_Catalog_V3_1.json` as the owner-reported procurement scope and `AgriSense_Embedded_Practical_Coding_Guide_V2_1.md` as an implementation supplement. Preserve the historical V1/V2 inventory, P4 acceptance and F05 executable and evidence. Do not re-open P4 as a separate lane. Do not make this change on an old or actively written branch without the successor's coordination.

## 1. Verified source baseline

Repository: `abdelrahmanmohamedhafez7-droid/Agrisence`.

Read-only inspection on 17 December 2026 used `arena/803721a2-agrisence` at `cf6ec59634987594c0a07ade0611f405cc4826ee` (F05 handoff documentation head; tested executable `9e1b164f7572885de40cee7f06526da78ada8907`). This is **not** a claim that it is the latest successor execution branch. Re-read the successor's current branch and compare with this baseline before making any edits.

Paths below are relative to `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`.

| Source | Verified Git blob | Finding |
|---|---|---|
| `docs/M3/OWNER_HARDWARE_INVENTORY_V2.json` | `fcd4ba2314a0c6f4c7cea2cb14d1d98d820bb1a3` | Historical V2 intended inventory, not active hardware configuration |
| `config/sensors_registry.json` | `a6f6b0967739688fa347caddb807e300f1787d28` | Logical source registry: legacy indoor/external fields; optional disabled tank level, flow, soil moisture, PPFD and weather API; not a physical BOM |
| `iot/f02_registry.py` | `844c43acc52f9a2eabd18f9e79a4b569f92e823a` | Scoped main/camera roles, revisioned channels, profiles, hardware inventory references and independent window resources |
| `iot/f02_ingest.py` | `8d42790ced6b202bf4705d02aaa2d951c66239d1` | Server-owned channel grant/scope and profile applicability checks |
| `iot/f01_contracts.py` | `33b3d6330de56f6df14e97790a25e30c21a0f45f` | Frozen V3 wire contract; finite numeric telemetry; exact channel, unit, quality, observation time and provenance |
| `services/water_source.py` | `290595099f128726568e0670addf91276555dfcd` | Structured single-float state/polarity/freshness evidence supported; not proof of paired high/low admission |
| `services/pump_simulation.py` | `c6fa63cf42435d188d53bb60ebf0f8a396b9c804` | Software-only pump lifecycle consumes water-source resolver; explicit legacy percentage path distinct from structured evidence |
| `rules/rule4_dynamic.py` | `be810d42f173b09e20a33b05f6d6470d971e6404` | Legacy percentage-based `_tank_state` requires `%`; two discrete switches cannot be inserted as invented percentages |
| `docs/M3/M3_B_HARDWARE_INPUT_COMPATIBILITY.md` | `7d875e9e5ae9e62ec7422d1ebd2591f989e7e937` | Existing compatibility limitations and historical model feature assumptions |

P4 development package remains on `parallel/p4-embedded-handoff` / `916d80ad08307e345d620b7474284710567bb830`. Its `HARDWARE_MEASUREMENT_AND_BINDING_MATRIX.md`, `COMMAND_AND_RECEIPT_CONTRACTS.md`, `WIRE_MESSAGE_CONTRACT_REFERENCE.md` and `MQTT_TLS_AND_TRANSPORT_PROFILE.md` were inspected; their historic pending labels require reconciliation with F05 and later actual evidence, not rewriting.

## 2. Owner scope and differences

The new list contains 18 component groups; the owner subsequently clarified that white is for nighttime camera illumination and that one float is placed at the lower tank level and one at the upper tank level. It includes two SG90 servos, two tank switches (one low and one high) and three LM2596 converters. Four LED colours are specified, not individual quantities. Other unspecified counts and model revisions are left unknown. Do not copy historical quantities into the as-built record without confirmation.

| Area | V2 historical | Owner list now | Required treatment |
|---|---|---|---|
| Camera | ESP32-CAM AI-Thinker + OV2640 | ESP32-CAM OV3660 | Update hardware profile and firmware target; check actual board/driver, PSRAM, supported JPEG settings and actual image quality. Maintain G03 byte-bound receipt and inference contract. |
| Power conversion | XL4015 ×2 | LM2596 adjustable ×3 | Update passive inventory and actual power/thermal/load review. No new telemetry or backend rule just because the converter changes. |
| Indicators | Red/green/yellow | Yellow/red/white/green | Preserve existing three colour meanings. White is owner-assigned greenhouse night illumination for OV3660 capture. Timing policy, node ownership, electrical/thermal and exposure review pending; no new wire message assumed. |
| Water level | Two discrete floats already in V2 | Exactly two: one lower and one upper tank position | Restore the pair to the practical guide. Qualify pair acquisition, freshness, polarity, placement, contradiction handling and trusted mapping to the existing water-source authority. |
| Pump | R385 12V | 12V pump, model unspecified | Keep resource identity and bounded R4 semantics; exact pump model, load, flow and duty review pending. |
| RS485 interface | MAX3485 named candidate | RS485-TTL, exact IC unspecified | Do not assume chip, levels, UART parameters, register map or scaling. |
| Buzzer and discrete passives | Active 5V, 2N2222 and specific resistor values in V2 | Buzzer, transistors, resistors | Do not silently freeze type, voltage, values or quantities. |
| Hose | 6 mm / approximate length | Hose | Actual dimensions and hydraulic compatibility pending. |
| Other V2 accessories or proposed additions | Historical record | Not in new owner list | Not part of the current confirmed component scope. Preserve safety constraints and record absent/unverified capabilities; no automatic purchase or deletion of historical provenance. |

The other primary components remain in the catalog: ESP32-WROOM-32, BME280, ZTS-3002, BH1750, MQ-135, YF-S401, 5V pump relay, SG90 ×2, 12V 5A supply. No additional CO2, radiation, weather or window-position sensor is assumed.

## 3. Backend compatibility contract (no invented channel identifiers)

Use existing registry/adapter contracts, not a second domain authority. Map actual devices to reviewed measurement types, units, methods, versioned profiles and scoped channel IDs from the active source; the following is a semantic crosswalk, not a proposed wire schema or live enrollment.

| Component | Valid semantic contribution | Prohibited substitution / remaining evidence |
|---|---|---|
| BME280 | Temperature, RH and pressure from its actual location | No independent outdoor reading; pressure is not automatically a trained-model input |
| ZTS-3002 through RS485-TTL | Verified soil moisture, temperature, EC, pH and device-reported NPK where supported by exact manual | No guessed registers, soil depth or laboratory-equivalent NPK claims |
| BH1750 | Lux | No direct Iglob, PPFD or DLI substitution |
| MQ-135 | Raw gas response | No calibrated CO2 ppm feature |
| YF-S401 | Pulse count, measured elapsed interval, calibrated volume/flow if approved | No assumed calibration, pump-on or ACK as delivered volume |
| Two float switches | One lower and one upper tank contact with verified polarity and freshness | No percent; high-wet/low-dry is contradictory; missing or stale pair is unknown |
| Relay / 12V pump | Independent pump resource, bounded authorized operation | No GPIO/ACK as physical flow or measured delivery |
| SG90 ×2 | Two independent window resources | No PWM angle as physical position or trained VentLee/Ventwind feature |
| OV3660 camera | Color JPEG, bounded capture/upload/receipt | No MCU inference requirement; upload != disease result; no automatic transfer of camera-domain validation |
| Red / green / yellow | Existing P4/G04 indicator semantics | Yellow only after matching durable image receipt; no inference-success meaning |
| White LED | Owner-confirmed night illumination for camera | Timing/driver/exposure qualification pending; no invented field, no daylight/irradiance or diagnosis claim |
| Buzzer | Approved local critical alarm | Mute != resolution; no assumed type/driver |
| Power supply / buck / hose / passives | Reviewed hardware configuration | No fake electrical or water telemetry |

Keep real, simulation, degraded and unavailable states distinct. R1–R5 and trained feature contracts remain backend-owned. Missing CO2, irradiance, external context or measured window feedback must remain explicit; no model retrain, silent fallback or invented measurement. F01 schema/profile evolution only if evidence demonstrates necessity and General Central approves a versioned compatible change.

## 4. Finite integration directive for successor Central / Arena

Perform this within the current authorized integration checkpoint, or as a small bounded additive documentation/adapter increment coordinated by General Central; no independent new lane, no parallel writes to the same path. Do not restart passed F01–F05/P4 campaigns just to update a BOM.

1. Authenticate and identify the actual current successor ref, HEAD/tree/parent, exact tested base, current checkpoint and protected refs. Read this catalog and compare to the latest active inventory, binding, rule, camera and indicator source. Record differences before touching any code. No reset, force-push, merge or protected-branch update.
2. Add a versioned owner inventory (V3.1, superseding the V3 draft) in the proper existing inventory namespace; preserve V1/V2 exact bytes and their historical references. Reconcile active documentation/profile selection and any consumers that actually require the inventory. Do not blindly replace strings across historical evidence or change frozen hashes. Record source/manifest differences and approved scope. Do not insert unverified GPIO, register, calibration, polarity, exact model or physical capability values.
3. Inventory the actual F02 channel/profile/binding and Rule4 structured source consumers. Preserve low and high switch identity separately. Design the minimal trusted pair adapter to the existing water-source authority if applicable; reject unknown polarity, stale/missing data, cross-scope data and contradictory pair; never route a fabricated `%` value into the legacy path. If a new versioned data contract is truly required, document exact conflict and obtain scope approval before changing the frozen contract. Keep local firmware protection independent of backend communication.
4. Reconcile OV3660 with actual camera board/driver/build metadata and G03 image contract. Keep the existing protected JPEG admission, 15 MiB wire limit, content hash, actual decode, capture identity, durable receipt and model provenance. Preserve the camera capability as unqualified for real operation until actual target/camera evidence arrives. Do not change the model or class mapping because the sensor variant changed.
5. Reconcile red/green/yellow and buzzer with actual G04/P4 indicator contracts. White role is now owner-defined: greenhouse night illumination for camera capture. Reconcile the lighting request lifecycle with G03 and any applicable G04 fault reporting. Agree with the team on continuous night vs capture-window timing, node ownership, safe output limits, failure and exposure behavior; keep physical output disabled until qualified. Treat power/hydraulic components as configuration and evidence, not automatic software capabilities. Maintain independent Window A/B and pump authority.
6. Run only source-impact-appropriate tests first. At integration, verify actual scoped telemetry/profile mapping, float truth table and all invalid/contradictory cases, no false percentage or pump permission, stale/restart/cross-tenant handling, pump lifecycle/flow evidence, independent windows, camera JPEG valid/invalid/duplicate/receipt separation, indicator priority/duplicate, separate night-light request, missing configuration or unqualified driver refusal, exposure/lighting failure, and no confusion between white illumination and yellow receipt semantics. For documentation-only changes, verify path/hash/manifest and inventory consistency; do not claim executable qualification. Add relevant broader regression only for a stable changed executable. Keep original test receipts intact.
7. Commit and publish only coherent authorized changes on the successor execution branch, with exact candidate SHA/tree/parent, changed paths, test commands, raw results, protected refs and authenticated readback. Return explicit `CATALOG_IMPORTED`, `BACKEND_BINDING_VERIFIED`, `DUAL_FLOAT_ADAPTER_VERIFIED`, `OV3660_TARGET_QUALIFIED`, `WHITE_LED_ROLE=OWNER_CONFIRMED_NIGHT_CAMERA_ILLUMINATION`, `WHITE_LIGHT_INTEGRATION_VERIFIED`, `PHYSICAL_ENABLEMENT`, each with actual status/evidence. If not proven, use `PENDING` or `NOT_RUN`, never an inferred pass.

## 5. Acceptance and operating limits

- All new inventory claims are owner-reported; no actual pin map, board revision, Modbus manual, calibration, target firmware build, power/hydraulic or physical commissioning evidence was supplied for this update.
- No active Backend source or GitHub ref was modified during preparation of this companion. The source findings are read-only observations, not an executed integration test. The successor must publish the versioned alignment and qualify any affected executable path before asserting alignment complete.
- Do not require additional purchases by default. Missing essential protection, feedback, calibration or electrical review restricts affected physical operation; report the limitation and use a safe simulation/read-only demonstration if appropriate. No bypass or fake data.
- Current intended milestone order remains G01–G06 then Engineering GUI and applicable Embedded/Hardware integration; reconcile the hardware catalog now as a controlled input without unnecessarily stopping unrelated G01 work. No Flutter dependency for Engineering GUI testing. Gate SW and Gate FULL remain distinct.
