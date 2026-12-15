# D58-B Camera Stub & Ventilation Scope Qualification

**Executed under General Central decisions `F04_D58_CAMERA_STUB_SCOPE_01` and `F04_D58_VENTILATION_EVIDENCE_SCOPE_01`.**

## 1. Original F04 Camera Requirement vs G03 Boundary
Per `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V3.md` (§132) and `docs/M3/AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md` (§6.5, line 282 & line 338), F04 requires a **runnable camera command stub** (`capture_request`, `capture_status`, heartbeat) separated from HTTP/HTTPS image upload and disease inference (which belong to **G03**).

| Feature / Predicate | Disposition in F04 | Measured Verification |
|---|---|---|
| `CAMERA_HEARTBEAT_ADMISSION` | **SUPPORTED & QUALIFIED** | `test_G5_a`, `test_G5_c`, `test_G5_j` — independent camera identity (`n2` / `device-two`), separate boot/session/sequence, F01 heartbeat admitted to durable F02 `iot_event` over real Mosquitto + `f04_identity_forward.so` |
| `CAPTURE_COMMAND_STUB` | **SUPPORTED & QUALIFIED** | `test_G5_d`, `test_G5_e`, `test_G5_f` — F01 `capture_request`/`capture_status` correspondence, closed vocabulary, duplicate capture ID refusal |
| `CONNECTED_CAPTURE_ADMISSION` | **UNSUPPORTED / G03 DEPENDENCY (CLEANLY REFUSED)** | `test_G5_i` & `test_D58_camera_connected_capture_status_is_refused_without_admission` — `'capture_status'` absent from `INBOUND_DELIVERY_KINDS`; real broker `capture_status` delivery refused at `transport` stage (`malformed_message_contained` / `TransportRefused`) with `ingress_admitted=0`, `iot_event=0`, `iot_observation=0`, `iot_ingest_attempt=0` |
| `JPEG_UPLOAD_RECEIPT` | **OUT OF F04 SCOPE / G03** | `test_G5_g` — synthetic payload is non-JPEG and not persisted |
| `INFERENCE_COMPLETION` | **OUT OF F04 SCOPE / G03** | `test_G5_h` — no plant diagnosis / inference generated or claimed |

## 2. Ventilation Scope & `_vent_clock()` Docstring Correction
- Edited **only** the `_vent_clock()` docstring in `tests/test_f03_cp03_connected.py` to remove the false reference to the nonexistent `test_B_nighttime_ventilation_is_not_forced_open` and accurately document day (`24–29 °C`) vs night (`16–22 °C`) target band evaluation. Zero executable assertions or behavior in `tests/test_f03_cp03_connected.py` were changed (`8 passed, 92 deselected` under `-k "window or vent"`).
- Added narrow coverage control `tests/test_f04_d58_camera_and_vent_scope.py::test_D58_vent_day_night_target_selection_and_demand_evaluation`:
  - Identical `24.0 °C` indoor / `18.0 °C` outdoor conditions evaluated under `12:00 UTC` (day target `24–29 °C` -> `hold`) vs `22:00 UTC` (night target `16–22 °C` -> `recommend_open` with `temperature_high_with_cooler_outdoor`).
  - Daytime `31.0 °C` (> `29.0 °C` ceiling) -> `recommend_open`; nighttime `19.0 °C` (within `16–22 °C`) -> `hold`.
- **Policy boundary preserved (`C4-2`):** zero production ventilation rules, thresholds, weather-safety checks, dwell protections, or physical interlocks were altered (`services/vent_controller.py`, `services/vent_simulation.py`, `rules/` untouched).

## 3. Suite Verification
- `tests/test_f04_d58_camera_and_vent_scope.py` (`2` tests) + `tests/test_f04_camera_node.py` (`10` tests) + `tests/test_f04_dual_window.py` (`8` tests): **`20 passed, 0 failed, 0 errors, 0 skips`** (`40.27s`), receipt `junit-d58-camera-vent-scope.xml`.
- `tests/test_f03_cp03_connected.py -k "window or vent"`: **`8 passed, 92 deselected`** (`1.12s`).
