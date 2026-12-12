# P3-01 Known Limitations and Blockers

## 1. Environmental blockers (recorded, not worked around)

| ID | Limitation | Consequence for this checkpoint |
|---|---|---|
| L-01 | `fastapi`, `pydantic`, `uvicorn`, `httpx`, `pytest` are not installed in the execution environment (Python 3.11.2). | No backend import, route smoke test, or test-suite execution was possible. Every backend capability is classified `IMPLEMENTED_NOT_VERIFIED` or `BLOCKED`; none is claimed as runtime-verified. |
| L-02 | No browser or headless browser binary. | A4 rendering was verified only through the shipped Node DOM-stub smoke test. Real-browser layout, reflow, zoom, and assistive-technology behaviour are **not** verified. |
| L-03 | The checkout was shallow at entry. | `HEAD^` was initially unresolvable; one non-destructive `fetch --deepen=1` was required. The repository remains shallow (one level deeper); no history was rewritten. |
| L-04 | A4 is absent from the P3 base. | A4 could only be inspected at the immutable A4 commit via a scratch extraction. Any A4 path that later changes on the A4 branch would not affect this record. |
| L-05 | No Mosquitto broker, no MQTT client library, no ESP32 toolchain. | F04 transport behaviour was read as evidence, not re-executed. Firmware compilation is out of scope. |

## 2. Evidence limitations carried from the source material

| ID | Limitation | Where it matters |
|---|---|---|
| L-06 | F04 G8 reports `PARTIALLY_QUALIFIED` — 3 of 4 canonical runtime identities reproduced; GLVND 1.6.0 blocked on missing X11/XCB development headers. | Any statement that F04 runtime results are "qualified" is unsupported. G4–G7 results remain supplementary-runtime results. |
| L-07 | F04 G7 reports `GATE_PASSED` but explicitly retains the camera blocker. | Camera capture cannot be treated as connected/admitted. |
| L-08 | F04 G5 reports `GATE_PASSED_WITH_RECORDED_BLOCKER`; `capture_status` is excluded from `INBOUND_DELIVERY_KINDS`. | No connected capture admission exists; `P3-G-01`/`P3-G-02` are `BLOCKED`. |
| L-09 | F04 G3 is a simulator; no physical sensor was read and no ESP32 was flashed. | All 15 channels are `SIMULATION_ONLY`; no physical measurement claim is made. |
| L-10 | F04 CP02-R1 was published with `H3` caveat (publisher identity reconstructed rather than independently signalled by a broker auth plugin). | Not a P3-01 defect; recorded so downstream readers do not over-read CP02. |
| L-11 | `M3-B-RUNTIME-EXCEPTION-001` remains open in the plan documents. | Not re-tested here; not resolved by this checkpoint. |
| L-12 | The A4 interface-status matrix states `STATIC_INVENTORY_ONLY` and "NOT runtime-tested by A4" for `IMPLEMENTED_AT_R12` routes. | The A4 matrix is not used as runtime evidence in this checkpoint. |
| L-13 | Historical acceptance records (F01 Gate A, F02-B3.1, F02-B3.2 S1) were issued at other commits. | They are not re-run and are not used to upgrade any status here. |

## 3. Known documentation inconsistencies observed during discovery

These do not block discovery but must be resolved before any implementation
checkpoint:

| ID | Observation | Evidence |
|---|---|---|
| I-01 | `soil_ec` unit is `'mS/cm'` in the F04 simulator's `SUPPORTED_CHANNELS`, while the hardware inventory lists `µS/cm` among soil units and the V4 plan's measurement table specifies `EC µS/cm /1000 = dS/m`. | `iot/f04_main_node.py` `SUPPORTED_CHANNELS`; `OWNER_HARDWARE_INVENTORY_V2.json` (`HW-615`, `units`); V4 §5.1 |
| I-02 | `humidity` unit is `'%'` in the simulator, while the inventory and model contract use `%RH`. | `iot/f04_main_node.py`; `config/feature_mapping.json` (`Rhair`, `%RH`) |
| I-03 | `raw_adc` is typed `int` in `HardwareState` but documented as "raw ADC"; no bit depth or reference voltage is recorded. | `iot/f04_main_node.py` |
| I-04 | The REST sensor registry exposes 7 logical sources and 10 model features, while the F04 simulator exposes 15 physical channels. The two vocabularies are not one-to-one and no adapter maps them. | `config/sensors_registry.json`, `config/feature_mapping.json`, `iot/f04_main_node.py` |
| I-05 | The V3 plan states the current catalog as 18 open-field + 9 greenhouse crops; the profile file contains 20 entries (18 active + 2 archived). The numbers are consistent only if the two archived cereals are excluded. | `AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md` §2; `config/profiles_dynamic_draft.json` |
| I-06 | `config/crop_models.json` exposes only 2 climate-model crops, while 20 crop profiles exist. Catalog eligibility and model availability are separate axes and are not expressed by a single field. | `config/crop_models.json`; `config/profiles_dynamic_draft.json` |

## 4. Explicit non-blockers

* The absence of a live backend runtime is an environment limitation, not a
  discovery blocker: the route and contract inventory was completed by direct
  source inspection and is fully attributable.
* The absence of A4 from the P3 base is expected; the assignment anticipated it
  and required recovery from the immutable A4 ref.
* The absence of a real browser does not block the P3-01 deliverable, which is
  a discovery and contract record rather than an acceptance test.

## 5. Safety statement

No physical effect was produced, requested, or simulated through a real
actuator. No credential was read, stored, or transmitted. No owner database was
opened for write. No broker, device, or network endpoint was contacted.
