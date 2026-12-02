# A4 Flutter Package — State Mapping (required states → actual R12 domain terminology)

Machine-readable version: `state-mapping.json`. The mapping uses **actual existing domain
terminology**; shared contracts are NOT changed by this package. Implementation status
(`IMPLEMENTED_AT_R12`) and evidence status (static source, fixture-only validation) are separate
dimensions.

## Required eight states

| Required state | Pump simulation (api/app.py:872-973) | Vent simulation A/B (api/app.py:1543-1710, 1965-2140) | Water accounting (api/app.py:775-869) | Disease pipeline (agrisense/api.py:68-103; unified_workflow.py:1421-1501) |
|---|---|---|---|---|
| `requested` | POST operations with decision inputs (event_id, crop/stage, moisture, dose inputs, water_source\|water_level) | decision inputs + explicit measurements + advisory `desired_state` (open\|closed) | Rule4 advisory `recommended_dose_ml` (never authoritative) | multipart upload request (crop_type, setting, model_version?) |
| `desired` | server-recomputed Rule4 recommendation (dose/limits/runtime/flow/tolerance) bound into operation — never caller values | Rule3/vent decision target for explicit window a\|b | — | — |
| `authorized` | double opt-in (`simulation` AND `simulation_confirmed` literal `true`) + persisted context re-verified per mutation + (farm,plot) resource match | double opt-in + server-recomputed evidence; manual ops bound to authorizing override (`manual_override_id`; unknown AND foreign-scope ids share one controlled 404) | trusted adapter token (403 fail-closed) | registry `select_model` gate + content-type gate |
| `acknowledged` | `event_type=acknowledge` | `event_type=acknowledge` | trusted state write recorded | image received & validated (`image_validation`) |
| `running_or_moving` | `event_type=start` (simulated) | `event_type=movement_start` → `result_pending` | — | inference in progress (synchronous at R12) |
| `confirmed` | `stop` then `confirm`; delivered water ONLY via confirmed-dose (trusted measured delivery) | `confirm` WITH `reported_state`(open\|closed), `reported_quality`('ok'), `evidence_timestamp`, `provenance` | `record_confirmed_irrigation` measured events (delivered_ml>0, trusted timezone) | prediction + rule_5 guidance returned |
| `failed` | `fail` (reason/evidence) or `cancel` | `fail` / `cancel` | TrustedTimezoneUnavailable→503; persistence→503 (never silently zero) | ModelUnavailable/contract→503; invalid image/crop→422 |
| `unknown` | state not established (service_unavailable/internal_error/version conflict); **unknown stop is never safe completion** | position/state not established; `fault_assessment`; missing commissioned feedback cannot enable motion | — | image received but inference incomplete → `monitoring_partial_disease_unavailable` (`image_received:true`, `image_validation:"not_established"`, `prediction:null`) |

## Explicit NOT_APPLICABLE states (honest gaps, not fabricated mappings)

- **water_accounting / running_or_moving**: accounting has no movement state; the simulated delivery
  lifecycle lives in `pump_simulation_lifecycle` (acknowledged → running_or_moving → confirmed).
- **water_accounting / desired**: advisory Rule4 target volume only; never authoritative, never
  recorded as delivery.
- **disease_pipeline / desired**: the disease pipeline asserts no target state; guidance is advisory.
- **disease_pipeline / running_or_moving**: inference is synchronous at R12; the asynchronous
  capture/job pipeline is G03 (PLANNED).

## Workflow status vocabulary (api/unified_workflow.py)

`completed` · `monitoring_partial_without_image` · `monitoring_partial_disease_unavailable` ·
`monitoring_with_disease_result` · per-block `insufficient_data` · ventilation `failure_kind`
`service_unavailable` | `internal_error` (cycle & workflow). Missing/invalid/unsupported/unavailable/
stale/denied/internal are DISTINCT — never collapsed into success or generic unavailability.

## Mandatory non-equivalences (client UI must preserve)

1. **A pump command is not delivered water.** Delivered volume exists only through the confirmed-dose
   accounting contract (trusted, measured, timezone-bound).
2. **A servo command is not a confirmed window position.** Only `confirm` with reported_state/quality/
   timestamp/provenance establishes a (simulated) reported position.
3. **An uploaded JPEG is not successful inference.** Receipt ≠ `image_validation` ≠ prediction ≠ rule_5
   guidance ≠ diagnosis. Guidance `reviewed=false` is not specialist-approved.
4. **Two discrete float switches never establish continuous tank percentage** (`low_tank_pct` inputs are
   advisory thresholds, not fabricated measurements).
5. **Flow volume and flow rate are different quantities** (YF-S401 pulses; K-factor calibration profile
   required for mL; rate requires dt).
6. **BH1750 lux is not PPFD/Iglob**; **MQ135 response is not verified CO2**; one BME280 cannot give
   independent indoor+outdoor measurements simultaneously.
7. **Unsupported crops never receive another crop's model** (climate & disease: tomato/cucumber only).
8. **Simulation is never physical authority**: every pump/vent response carries `simulated:true`,
   `physical_pump_command:false` / `physical_vent_command:false`, `actuation_enabled:false`.

## Scope & identity

- `farm`/`plot` are scope partition keys (trim; non-empty strings when provided; omission = legacy
  default scope). They are **NOT authentication** and there is **no tenant system at R12**.
- Pump resource identity is canonical `(farm, plot)` only — crop/medium/method/environment are
  descriptive metadata, not reset boundaries (GET /api/v1/pump-simulation/accounting docstring).
- Vent windows are independent identities `a|b` (+`legacy`); never silently defaulted (CP03C-B).
