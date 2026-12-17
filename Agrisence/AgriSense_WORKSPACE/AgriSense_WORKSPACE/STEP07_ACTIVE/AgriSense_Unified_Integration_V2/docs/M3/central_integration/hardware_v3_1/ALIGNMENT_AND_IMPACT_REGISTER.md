# Hardware V3.1 — Versioned Alignment and Impact Register

**Register ID:** `HW_V3_1_ALIGNMENT_IMPACT_REGISTER`
**Version:** 1 (additive; supersedes no register — none existed for V3.1)
**Date:** 2026-12-17
**Directive:** GC-S01 / S01-CP01
**Execution ref:** `arena/92fe256e-agrisence` @ entry `cf6ec59634987594c0a07ade0611f405cc4826ee`
**Companion source bytes:** `PROVENANCE.json` in this directory
**Scope:** owner hardware scope reconciliation and source-impact registration only. **Documentation-only checkpoint.** No executable path was changed.

> `BACKEND_BINDING_VERIFIED` here means **the companion document's pinned F05 source audit was verified against the actual current source tree**. It does **not** mean the backend executable implements or is aligned to V3.1 functionality. That remains scheduled work (`G02`/`G03`/`G04`/`M4`).

---

## 1. Source audit reconciliation — pinned vs actual

The companion alignment document pins nine F05 source blobs. All nine were independently re-hashed against the actual current `HEAD` tree.

| Source (relative to backend root `R`) | Pinned blob | Actual blob at entry | Verdict |
|---|---|---|---|
| `docs/M3/OWNER_HARDWARE_INVENTORY_V2.json` | `fcd4ba23…bb1a3` | `fcd4ba23…bb1a3` | **MATCH** |
| `config/sensors_registry.json` | `a6f6b096…7d28` | `a6f6b096…7d28` | **MATCH** |
| `iot/f02_registry.py` | `844c43ac…e823a` | `844c43ac…e823a` | **MATCH** |
| `iot/f02_ingest.py` | `8d42790c…639d1` | `8d42790c…639d1` | **MATCH** |
| `iot/f01_contracts.py` | `33b3d633…1a0f45f` | `33b3d633…1a0f45f` | **MATCH** |
| `services/water_source.py` | `29059509…55dfcd` | `29059509…55dfcd` | **MATCH** |
| `services/pump_simulation.py` | `c6fa63cf…9c804` | `c6fa63cf…9c804` | **MATCH** |
| `rules/rule4_dynamic.py` | `be810d42…1e6404` | `be810d42…1e6404` | **MATCH** |
| `docs/M3/M3_B_HARDWARE_INPUT_COMPATIBILITY.md` | `7d875e9e…7e937` | `7d875e9e…7e937` | **MATCH** |

**Real differences found: none.** The companion's read-only F05 audit is accurate at the successor entry head. The companion was written against `arena/803721a2-agrisence@cf6ec596`; the successor's entry head is the same commit, so no reconciliation delta exists.

## 2. Inventory membership and explicit quantities

**18 component groups**, exactly as supplied. `quantity: null` means *not explicitly supplied by the owner* — it is **not** zero and **not** one.

| # | Historical ref | Component | Explicit qty | Backend boundary (as supplied) |
|---|---|---|---|---|
| 1 | HW-620 | ESP32-WROOM-32 | null | board profile / independent main node |
| 2 | HW-611 | BME280 | null | indoor readings; no second-location assumption |
| 3 | HW-615 | ZTS-3002 | null | exact variant/registers/units/method pending |
| 4 | HW-618 | RS485-TTL | null | chip, logic level, wiring unverified |
| 5 | HW-616 | BH1750 | null | not Iglob or measured PPFD |
| 6 | HW-614 | MQ-135 | null | not CO2 ppm |
| 7 | HW-612 | YF-S401 | null | calibrated flow and volume only |
| 8 | HW-619 | 5V relay module | null | polarity/rating pending |
| 9 | HW-623 | SG90 | **2** | independent commands; no verified position |
| 10 | HW-621 | 12V 5A power supply | null | not measured telemetry; load review |
| 11 | HW-624 | ESP32-CAM OV3660 | null | supersedes OV2640; driver/quality pending |
| 12 | HW-617 | 12V pump | null | exact model not confirmed; **do not assume R385** |
| 13 | HW-625 | LEDs: yellow, red, white, green | null | three status meanings + white illumination; physical output disabled |
| 14 | HW-626 | Buzzer | null | type/voltage/driver not inferred |
| 15 | HW-622 | LM2596 adjustable buck | **3** | supersedes XL4015 ×2; branch/load/thermal pending |
| 16 | HW-633 | Hose | null | dimension, length unconfirmed |
| 17 | HW-627/629/630 | Transistors, resistors | null | types, values, counts unconfirmed |
| 18 | HW-613 | Float switches (high and low) | **2** | one lower, one upper; independent polarity/quality/freshness; no percentage |

**Only three explicit quantities exist: SG90 = 2, LM2596 = 3, float switches = 2.** Four LED colours are confirmed; individual LED counts are **not** specified.

### 2.1 Supersession against historical V2 (26 components, all `quantity: 1/2/3/4`)

| Area | V2 actual | V3.1 actual | Treatment |
|---|---|---|---|
| Camera | `ESP32-CAM AI-Thinker + OV2640`, qty 1 (HW-624) | `ESP32-CAM OV3660`, qty null | **SUPERSEDED** (sensor variant); profile/driver/quality pending |
| Converters | `XL4015 DC-DC buck converter`, **qty 2** (HW-622) | `LM2596 adjustable buck converter`, **qty 3** | **SUPERSEDED** (type and count) |
| Indicators | `Red/green/yellow LED indicators`, qty 3 (HW-625) | yellow/red/white/green, qty null | **EXTENDED** + white role newly owner-defined |
| Water level | `Float switch (tank level)`, **qty 2** (HW-613) — count already 2, no placement | two floats, **one lower + one upper**, qty 2 | **SEMANTICS REFINED** (placement now explicit) |
| Pump | `R385 DC 12V pump`, qty 1 (HW-617) | `12V pump`, model unspecified | **GENERALISED**; R385 no longer asserted |
| RS485 | `MAX3485 RS485-TTL 3.3V`, qty 1 (HW-618) | `RS485-TTL`, IC unspecified | **GENERALISED** |
| Buzzer/passives | `Active 5V buzzer`, `2N2222`, `220 Ω`, `1 kΩ` | `Buzzer`, `Transistors, resistors`, qty null | **GENERALISED**; values no longer frozen |
| Hose | `6 mm ID hose`, qty 2 + 4 connectors | `Hose`, qty null | **GENERALISED** |
| Absent from V3.1 list | FTDI adapter, jumper wires, breadboard, hose connectors, IP65 enclosure, camera mount | not listed | **NOT part of current confirmed scope.** Preserved as V2 historical provenance; **no deletion, no automatic purchase** |

V2's `engineering_additions_not_confirmed_purchased` (`ADD-02` "appropriate white lighting for the camera zone", previously *NOT_CONFIRMED_PURCHASED*) is now **owner-confirmed present** in the catalog as the white LED. This is a status advance for that item; V2 bytes were **not** rewritten.

## 3. Semantic boundaries — normative for all future consumers

These are binding on any future executable alignment. Each is a prohibition against a fabricated measurement.

| Component | Permitted contribution | Prohibited substitution |
|---|---|---|
| **BME280** | temperature, RH, pressure **at its actual location** | fabricating a second outdoor location; assuming pressure is a trained-model input |
| **ZTS-3002** (via RS485-TTL) | soil channels **backed by the exact manual**; device-reported NPK only where supported | invented register addresses; assumed soil depth; laboratory-equivalent NPK claims |
| **BH1750** | **lux only** | Iglob, PPFD or DLI substitution |
| **MQ-135** | **raw gas response** | calibrated CO2 ppm |
| **YF-S401** | **raw pulse evidence** (+ measured interval) | volume/flow without verified calibration; pump-ON or ACK as delivered volume |
| **SG90 A / SG90 B** | two **independent** window resources | requested PWM angle treated as measured position; angle as VentLee/Ventwind feature |
| **Pump** | independent pump resource, bounded authorized operation | pump ACK as measured flow or water delivery |
| **LM2596 ×3 / 12V supply / hose / passives** | inventory + electrical/hydraulic **qualification obligations** | any new fabricated telemetry channel |

Existing implementation that already enforces several of these (verified, unmodified): `iot/sensor_math_reference.py` (`lux_ppfd_estimate`, `mq135_*`, `pulse_volume`/`pulse_flow` requiring `FlowCalibration`), `services/water_source.py` (unknown/stale/faulted fail closed; `switch_is_not_a_continuous_percentage`).

## 4. Dual float — required normalized truth table, verified against actual source

### 4.1 Required semantics (directive §3)

```text
LOW DRY  + HIGH DRY  = BELOW_LOW
LOW WET  + HIGH DRY  = BETWEEN
LOW WET  + HIGH WET  = AT_OR_ABOVE_HIGH
LOW DRY  + HIGH WET  = CONTRADICTORY_UNKNOWN
```

Missing, stale, unverified polarity, incorrect scope, invalid quality or placement uncertainty **must fail closed**. No invented percentage. Water evidence alone is **not** pump authorization.

### 4.2 Actual implemented source — found, and it is already paired

A reviewed versioned F02 profile **already exists** with paired low/high roles. **No new F01 channel identifier and no new wire enum is required or invented.**

| Element | Actual identity |
|---|---|
| Profile | `r2bc-independent_float_switches` v1, `schema_version 3`, `formula independent_float_switches` |
| Roles | `low`: float_switch/boolean/decoded · `high`: float_switch/boolean/decoded |
| Output | `tank_state` / `discrete_state` / `derived` |
| Classification | `synthetic` · `execution_context: offline_reference` · `commissioned: false` |
| Profile digest | `cbd36c53337116d579daec3304648d7a704b3495aa18c28253fc7163721963fc` |
| Profile file | `config/sensor_reference_profiles/f02-b3-1-r2c-authority-v7.json` (`ba3cb0e8…`) |
| Semantics | `iot/sensor_math_reference.py::tank_float_state_independent` (`7e1072cf…`), `::interpret_tank` |
| Wiring | `iot/f02_measurement_context.py::interpret_switches` (`9bdec030…`) |
| Catalog | `iot/sensor_profile_catalog.py` (`3b8ad8a4…`) — also `('low','high')` source roles |

Actual implementation (`tank_float_state_independent`):

```python
l = low  if low_active_high  else not low
h = high if high_active_high else not high
return {(False,False):'below_low',(True,False):'between_levels',
        (True,True):'above_high',(False,True):'contradiction'}[(l,h)]
```

### 4.3 Empirical verification (executed, read-only)

Evidence: `evidence/g01/s01-cp01-hardware-v3-1/DUAL_FLOAT_TRUTH_TABLE_VERIFICATION.json`

| Directive state | Internal state | Result |
|---|---|---|
| `BELOW_LOW` | `below_low` | **MATCH** |
| `BETWEEN` | `between_levels` | **MATCH** |
| `AT_OR_ABOVE_HIGH` | `above_high` | **MATCH** |
| `CONTRADICTORY_UNKNOWN` | `contradiction` | **MATCH** |

- **Polarity-normalization invariant: PASS across all 16 (declared-polarity × logical-state) combinations.** For any declared `low_active_high`/`high_active_high`, feeding raw levels consistent with that declaration yields exactly the required four-state table.
- **Fail-closed: PASS** — `commissioned=False → 'uncommissioned'`; `low=None → 'missing'`; `high=None → 'missing'`; `interpret_tank` additionally returns `'fault_or_unknown'` for non-ok quality and **raises `MeasurementRejected`** for deployment/location mismatch, duplicate `(node, channel)`, skew > `max_skew_seconds`, and non-boolean inputs.
- **No numeric/percentage path: PASS** — the output vocabulary is exactly `{below_low, between_levels, above_high, contradiction}` (plus `uncommissioned`/`missing`/`fault_or_unknown`); nothing is numeric.
- **No pump authorization: PASS** — the function returns a tank *state* only; `interpret_switches` returns simulation evidence with diagnostic, not authorization.
- **Physical commissioning refused:** the reference-policy validator rejects `commissioned: true` outright — `MeasureRejected('physical commissioning not permitted')`.
- Supporting suites: `tests/test_f02_b3_1_r2b_closure.py`, `…_r2b_partial_dispatch.py`, `…_r2c_partial_integration.py` → **254 passed, exit 0** (see `F02_FLOAT_SUITE_EXECUTION.txt`).

### 4.4 Remaining gap — the adapter that does *not* exist

`services/water_source.py` resolves **one** `tank.float_switch` (single switch, `closed_when_sufficient` / `closed_when_low`). There is **no** path from the paired F02 `tank_state` into the structured water-source authority, and no `tank_state` consumer in `pump_simulation`. Therefore:

- `DUAL_FLOAT_ADAPTER_VERIFIED=PENDING_G02`
- The F02 paired semantics are qualified; the **adapter into the water-source authority is not**.
- The legacy `rules/rule4_dynamic.py` `_tank_state` requires a `%` value. Per directive, discrete switches must **not** be injected as an invented percentage.
- Design constraint for G02: a minimal reviewed adapter must map `tank_state` → water-source availability **without** a percentage, deny by default for `contradiction`/`missing`/`fault_or_unknown`/`uncommissioned`, preserve both switch identities in provenance, and must not become pump authorization.

### 4.5 Residual — polarity and placement are not software-detectable

`R-S01-HW-POLARITY` (**OPEN**): explicit polarity is **required** and missing polarity is refused, but a **declared-but-incorrect** polarity silently produces a wrong state. Likewise `placement.exact_heights_verified=false` in the catalog means "one lower, one upper" is owner-reported, not measured. Software cannot close this. It requires physical verification at **M4-B05**. This is a genuine limit and is not waived.

## 5. White LED role vs. yellow receipt intent

| Aspect | White LED | Yellow indicator |
|---|---|---|
| Owner meaning | **greenhouse night camera illumination for OV3660 capture** | durable image **receipt** confirmation |
| Trigger evidence | capture-window lighting request | matching durable image receipt only |
| Never means | daylight/irradiance measurement; diagnosis; upload success | successful **disease inference** |
| State | role confirmed; timing policy `null`; **physical output disabled** | accepted semantics unchanged |

`WHITE_LED_ROLE=OWNER_CONFIRMED_NIGHT_CAMERA_ILLUMINATION` · `WHITE_LIGHT_INTEGRATION_VERIFIED=PENDING_G03/G04`
Pending by design: timing (continuous night vs capture window), node ownership, driver limits, thermal review, exposure behaviour. No new wire message or field is assumed.

## 6. OV3660 reconciliation

| Item | Status |
|---|---|
| Sensor supersession | `OV2640 → OV3660` recorded |
| Existing OV2640 references (not rewritten) | `iot/f04_camera_node.py` docstring, `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3/V4`, `docs/M3/M3_F_F01_A_DEVICE_IDENTITY_DESIGN.md`, `evidence/f04/cp03-continuous-device-lifecycle/08_G5_CAMERA_NODE.md`, V2 inventory |
| Preserved G03 contract | byte-bound JPEG admission, 15 MiB wire limit, content hash, actual decode, capture identity, durable receipt, model provenance |
| Model impact | **none** — no model or class mapping changes because a sensor variant changed |
| Actual board/driver/PSRAM/JPEG quality | **UNVERIFIED** — no target build or image supplied |
| `OV3660_TARGET_QUALIFIED` | **NOT_RUN** |

## 7. Impact schedule — G01→G06 and M4

Recorded here so the hardware update is not lost; **none of this is executed by this directive** (G02+ requires Central review of the returned G01 increment; the physical side needs M4).

| Gate | Hardware-derived obligation | Stage |
|---|---|---|
| **G01** | inventory provenance, trusted identity/profile references, device ownership compatibility for HW-611/620/623/624/613 | this checkpoint = provenance only |
| **G02** | durable structured acquisition; **paired-float adapter** (§4.4); mode isolation; no percentage; no pump authorization from water evidence | next |
| **G03** | OV3660 profile/capture integration; **separate night-illumination lifecycle** distinct from yellow receipt | scheduled |
| **G04** | fault/indicator/buzzer/degraded semantics **including illumination failure** | scheduled |
| **G05/G06** | integrated compatibility, replacement, failure, restart, end-to-end qualification | scheduled |
| **M4-B05** | real target source, actual wiring, calibration, measured electrical/hydraulic limits, target interoperability, GUI bindings, owner approval, **float polarity/placement verification** | physical |

## 8. Register residuals

| ID | Residual | Status |
|---|---|---|
| `R-S01-HW-POLARITY` | declared-but-incorrect float polarity / unverified placement heights | **OPEN** → M4-B05 |
| `R-S01-HW-ADAPTER` | paired-float → water-source adapter absent | **OPEN** → G02 |
| `R-S01-HW-OV3660` | OV3660 board/driver/JPEG quality unverified | **OPEN** → G03/M4 |
| `R-S01-HW-WHITE` | white-light timing/node/driver/thermal/exposure policy null | **OPEN** → G03/G04/M4 |
| `R-S01-HW-POWER` | LM2596 ×3 branch config, load, thermal; 12V 5A derating | **OPEN** → M4 |
| `R-S01-HW-PUMP` | exact pump model, flow, duty | **OPEN** → M4 |
| `R-S01-HW-SOIL` | ZTS-3002 variant/registers/units/method | **OPEN** → M4 (blocks fabricated soil alignment) |
| `R-S01-HW-COUNTS` | 15 of 18 groups have no explicit quantity | **OPEN** (owner input) |

## 9. Checkpoint status ledger (CP01)

```text
CATALOG_IMPORTED=PASS
BACKEND_BINDING_VERIFIED=PASS (pinned F05 audit matched actual source, 9/9; NOT an executable V3.1 alignment)
DUAL_FLOAT_ADAPTER_VERIFIED=PENDING_G02 (paired F02 semantics verified 4/4 + 16/16; adapter into water-source authority absent)
OV3660_TARGET_QUALIFIED=NOT_RUN
WHITE_LED_ROLE=OWNER_CONFIRMED_NIGHT_CAMERA_ILLUMINATION
WHITE_LIGHT_INTEGRATION_VERIFIED=PENDING_G03_G04
PHYSICAL_ENABLEMENT=FALSE
EXECUTABLE_PATHS_CHANGED=NONE
HISTORICAL_V1_V2_PRESERVED=TRUE
```
