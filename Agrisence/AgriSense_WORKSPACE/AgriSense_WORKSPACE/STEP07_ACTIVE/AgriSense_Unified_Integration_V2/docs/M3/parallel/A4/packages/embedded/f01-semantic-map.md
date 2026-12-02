# F01 Semantic Map — Embedded-Side Integration Reference (A4-03)

Status: REFERENCE_OFFLINE_ONLY. This map binds fixed-hardware measurement
semantics to the accepted F01 wire contract (`f01-msg/1.0`/`2.0`/`3.0`) so the
embedded lane never promotes a command, a float, or a photo into a physical
authority it is not. Every row states what the F01 body may carry, what it may
NEVER be interpreted as, and the required consumer behavior. The authority for
the wire shapes is `contracts/f01/` (read-only reuse; see
`PACKAGE_SOURCES.json`). The science limits are the fixed-hardware limits
recorded in the backend sources and F01 evidence — A4 invents no new
calibration.

## 1. The ten fixed-hardware non-equivalences (hard rules)

| # | Wire field (F01 body) | May mean | MUST NOT be interpreted as | Required consumer behavior |
|---|----------------------|----------|----------------------------|----------------------------|
| 1 | telemetry `value`/`unit` for channel class `sim-tank-level-float` (digital float switch readings) | A discrete switch state (dry/wet) as delivered by the fixed sensor | A continuous tank percentage (0–100 %) | Render as state only. Never interpolate, scale, or map a float reading to tank percent. No F01 channel at R12 carries a calibrated tank volume. |
| 2 | telemetry `value`/`unit=V` for the flow channel (`sim-flow-pulse`, pulses) | A pulse count / pulse-derived flow **rate** in the fixed unit of the configured sensor | A delivered volume (liters) without an integration window and calibration constant | A volume claim requires an explicit integration window and the fixed calibration constant; until then display "rate" semantics only. Flow volume ≠ flow rate. |
| 3 | telemetry `value`/`unit=lux` (ambient light channel `sim-lux`) | Illuminance in lux | PPFD in µmol·m⁻²·s⁻¹ | Never apply a generic lux→PPFD conversion to claim photosynthetic flux; PPFD requires the dedicated quantum sensor channel of the fixed hardware. lux ≠ PPFD. |
| 4 | telemetry `value` from the MQ-135 gas channel (`sim-mq135`, raw ADC/resistance ratio) | A qualitative air-quality trend on the fixed MQ-135 characteristic | A CO2 concentration in ppm | Never label MQ-135 output as CO2. The fixed hardware has no CO2 sensor at R12. MQ-135 ≠ CO2. |
| 5 | command/result body `position` degrees for the servo resource | A commanded angular setpoint (v3 `command.body.position_degrees`, echoed by `result`) | The measured physical shaft position | A position claim requires a feedback channel; the fixed servo has no closed-loop position feedback at R12. Servo command ≠ achieved position. |
| 6 | command body `pulse_count`/duration for pump resources (`pump_a`, `pump_b`) | A commanded actuation quantity (pulses/seconds) sent to the driver | Delivered water volume | Delivered volume requires the flow channel integration (row 2) plus acknowledged completion. A pump command is an intent, not a delivery. Pump command ≠ delivered volume. |
| 7 | `image_upload.body.byte_length`/`bytes_sha256` and `image_receipt` | Proof that a JPEG byte-string was durably received | Any inference, diagnosis, or quality verdict | Receipt means durable storage only. Any disease/quality statement requires the separate inference pipeline (`/api/v1/disease/predict` family) and its own confidence semantics. JPEG ≠ inference. |
| 8 | guidance/recommendation payloads surfaced to the embedded lane (REST mock v2 projection only) | A planned, offline decision-support reference | An executed action or an irrigation/ventilation command | Recommendations are decision support. They never auto-convert into actuation. Recommendation ≠ delivery. |
| 9 | `ack`/`result` bodies with `status=accepted`/`completed` | Contract-level acknowledgment that the message was structurally valid and processed in simulation | Physical completion of the commanded action | In simulation the physical_pump_command flag is false and actuation_enabled=false; physical execution is Gate D territory and is NOT verified at the R12 baseline. |
| 10 | `heartbeat.body.status` values | Liveness/health self-report of the simulated node | A safety certification or a sensor calibration status | Heartbeats say "alive", not "calibrated" or "safe". Calibration state has no F01 channel at R12. |

## 2. Channel semantics at the R12 fixed hardware

F01 telemetry readings carry `channel_id`, `value`, `unit`, `quality`,
`provenance`, `observed_at` (v3). The accepted vector set demonstrates
channels such as `sim-air-t` (°C), `sim-air-rh` (%), `sim-soil-moisture` (%),
`sim-lux` (lux), `sim-flow-pulse`, `sim-tank-level-float`, `sim-mq135`,
`sim-ph` — all `provenance=synthetic_fixture` in simulation. Rules:

- `quality` (`ok`/`degraded`/`stale`/`failed` where present) is a data-quality
  label from the fixed sensor chain; it is not a calibration certificate.
- `provenance` distinguishes `synthetic_fixture` from live-simulated sources;
  the embedded consumer must surface provenance next to any value.
- Unit strings are fixed per channel class. A consumer that receives an
  unexpected unit for a channel class must flag `degraded`, never guess a
  conversion.

## 3. Command/actuation semantics (simulation-only at R12)

Downstream commands in F01 (`command`, `capture_request` kinds) exist to
exercise the contract in simulation:

- Pump/vent commands carry `simulated: true`, `physical_pump_command: false`,
  `actuation_enabled: false` (same envelope discipline as the REST mock v2
  projection).
- `command_ack` acknowledges contract receipt; `command_result` reports
  simulation completion. Neither may be displayed as "water delivered" or
  "vent moved".
- A/B resources (`pump_a`, `pump_b`, `vent_a`, `vent_b`) are independent
  logical resources with independent bindings and sequence streams; see
  `resource-ids.json`.

## 4. Image/capture semantics

`capture_request` (down) → `capture_status` (up) → `image_upload` (up) →
`image_receipt` (down) is a storage-integrity flow, not an imaging
pipeline. Bounds from the accepted contract: raw document ≤ 65,536 bytes;
image `byte_length` ≤ 15,728,640 bytes; `bytes_sha256` is lowercase hex of
the received bytes. The receipt status vocabulary (`durable`, …) describes
storage, never image content.

## 5. What this map is not

- Not a calibration document: no new conversion factors, no sensor selection,
  no threshold invention (fixed-hardware science limits only).
- Not firmware guidance: no pins, registers, wiring, or flashing steps
  (A4 lane boundary; embedded implementation belongs to a later gate).
- Not a second canonicalization authority: integrity uses the accepted F01
  JCS/SHA-256 references verbatim (`contracts/f01/vectors/`,
  `verify-node.cjs`; see `f01-reference-verification.md`).
