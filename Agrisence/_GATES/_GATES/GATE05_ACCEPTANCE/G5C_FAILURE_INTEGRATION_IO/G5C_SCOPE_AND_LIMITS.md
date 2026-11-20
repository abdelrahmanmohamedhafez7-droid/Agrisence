# AgriSense Step07 — Gate05 G5C Failure/Integration/Safety I/O Capture

## Purpose
Verify and **capture every actual HTTP input and output** of deterministic failure, boundary and multi-component scenarios. G5C does not add features and does not repair code; it documents gaps for user review.

- **17 scenarios**: weather outage, stale weather, missing location, two distinct research-screen cases, greenhouse indoor-vs-outdoor, missing pH/weather, 48-hour-old telemetry, invalid numeric sensor input, unsupported units envelope, replay and cross-farm isolation, cadence reset, missing six climate samples, opt-in metadata decision history, six-sample virtual no-op ACK, rejected actuator request, and read-only G5B image/climate trace audit.
- The last trace-audit case is **not an HTTP call nor a new inference**. It reads two existing G5B combined image+climate outputs, records the separate scoped climate status alongside the legacy V1 climate text and flags the difference as **OPEN_REVIEW**, not resolved.
- P2B comparison uses only research-band overlap and **never** authorizes planting. For G5C, the weather provider result is *injected deterministically* to test success/failure paths. G5B used real model weights; P1B separately verified live Open-Meteo. No live network calls are made by G5C.
- The scoped readings API expects 10 model-ready feature numbers; it does **not** demonstrate a production sensor-unit conversion bridge. `units` is intentionally rejected at schema level.
- All SQLite runtime and M11C history writes happen in a temporary OS folder, deliberately structured to meet the M11C safe-path constraint; the data is destroyed on exit. No project DB changes.
- No ESP32 hardware, pump, irrigation commands, automatic disease treatments or physical output are authorized or sent.
- `HTTP 422/409` are expected for some negative tests. Acceptance requires **explicit expected rejection and unchanged state**, not all HTTP 200.
- Full prior Windows regression is rerun with isolated DB; no code files are installed or changed.

## Limitations
No physical sensor calibration, weather agricultural score, new crop activation, clinical/agronomic field validation, externally supplied simulator, real-world feedback/dynamics, or disease-class correctness claim. The old G5B output only exposes top-1 class/confidence; Top-3 would require a separately reviewed read-only API extension, not fabricated values. The user has not yet accepted G5B disease classification labels.

## Gate policy
Gate05 still open. Do not move to Gate06/07 or deliver Step08 as fully accepted until all G5A/G5B/G5C/G5D outputs are shown and the user explicitly approves; blocked external agronomic/simulator dependencies remain disclosed.
