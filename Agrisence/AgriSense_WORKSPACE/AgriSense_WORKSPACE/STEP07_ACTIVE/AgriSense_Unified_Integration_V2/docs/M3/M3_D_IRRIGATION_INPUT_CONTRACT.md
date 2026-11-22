# M3-D — Irrigation Input Contract

**Status:** implemented (software-only simulation)
**Date:** 2026-11-22 (UTC)
**Companion:** `M3_D_IRRIGATION_ARCHITECTURE.md`

---

## 1. Common `irrigation` block (workflow HTTP)

```json
{
  "environment": "open_field" | "greenhouse",
  "scenario": "monitor_existing_crop",
  "crop": "tomato",
  "stage": "vegetative",
  "irrigation": {
    "medium": "mineral_soil",
    "moisture_method": "capacitive_calibrated",
    "moisture": {"value": 25.0, "unit": "%VWC", "timestamp": "<ISO>",
                 "method": "capacitive_calibrated", "quality": "ok",
                 "source": "sensor"},
    "water_source": { ... }             // structured M3-D contract (required or legacy water_level)
    // OR
    "water_level": {"value": 80.0, "unit": "%", "timestamp": "<ISO>",
                    "quality": "ok", "source": "sensor"},
    "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
             "max_daily_ml": 400, "max_run_s": 300,
             "flow_ml_per_min": 20, "min_response_pct": 0.5},
    "farm": "al_zahra",
    "plot": "A-7",
    "low_tank_pct": 5.0,
    "actual_flow_ml": null,
    "require_flow_feedback": false,
    "tank_unit": "%",
    "simulation": true,
    "simulation_confirmed": true,
    "state": { ... }                    // optional client claim; never trusted
  }
}
```

### Required

- `medium` — string (non-empty)
- `moisture_method` — string (non-empty)
- `moisture` — object with finite numeric `value` plus ISO-8601 `timestamp`
- `dose` — object with positive, finite numeric `dose_ml`, `wait_s`, `max_cycle_ml`,
  `max_daily_ml`, `max_run_s`, `flow_ml_per_min`

### Required: exactly one of

- `water_source` — structured (per the water-source contract)
- `water_level` — legacy continuous-tank reading (greenhouse compatibility)

### Required for open_field

- `simulation: true` **and** `simulation_confirmed: true` (explicit software-only opt-in)

### Strict validation rules

- `simulation`/`simulation_confirmed` must be literal booleans; strings/integers/null are rejected.
- A `state` claim is reported but never used to lower/reset daily/cycle usage —
  the server-persisted state (scoped by farm/plot) is authoritative.
- Farm/plot in the block must match the effective request scope (top-level wins);
  conflicting scopes are rejected (422).
- `water_source` and `water_level` together are rejected (ambiguous evidence).
- `water_source` fields are depth-validated at the workflow boundary
  (type discriminator, tank object required, float_switch vs level_pct mutual
  exclusion, network/alternative objects required).

### Explicitly rejected (never accepted for the decision)

- Production thresholds for open-field crops: the `truth_discipline`
  production/verifier thresholds are not consulted for open-field irrigation
  decisions. Open-field irrigation is software-only and is marked `simulated`.
- Tensiometer readings for %VWC-paired profiles (coco/tensiometer profile is
  disabled, not a silent conversion).

## 2. Simulation lifecycle inputs (pump_simulation)

### Create

```
event_id            string (required)
farm, plot          string|null (scope; null = legacy unscoped)
crop                string (required)
medium              string (required)
method              string (required)
environment         "open_field" | "greenhouse"
proposed_dose_ml    finite > 0
estimated_run_s     finite >= 0 | null
nominal_flow_ml_per_min  finite > 0
max_daily_ml        finite > 0
max_cycle_ml        finite > 0
max_run_s           finite > 0
payload             object (optional, non-authoritative)
```

### Transition

```
event_id            string (required)
event_type          "acknowledge" | "start" | "stop" | "confirm" | "fail" | "cancel"
expected_version   non-negative integer (>= 1)
evidence            object (required for confirm/fail; evidence-type-specific)
farm, plot          optional; must not conflict with the operation
```

## 3. Moisture validation contract (common)

The decision path validates:

- `value` is finite (NaN/Inf rejected, never fabricated or normalized to 0)
- `unit` is in the accepted %VWC units (`%VWC`, `VWC%`, `% volumetric water content`, `m^3/m^3` etc.)
- `method` is in the accepted measurement methods for the profile
- `timestamp` is timezone-aware and within the freshness window
- `quality` is `"ok"` (or absent) — non-ok quality is rejected at the caller contract
- `source` is present (honest provenance, no silent fabrication)

ZTS-3002 capacitive-style sensors are **NOT** auto-classified as calibrated %VWC.
A `zts3002` sensor is only trusted when it reports %VWC and the method is
`capacitive_calibrated` — an explicitly supplied method name is required.
Tension (kPa) vs VWC (%VWC) is never mixed.

## 4. Dose/limits input contract

- `dose_ml`, `max_cycle_ml`, `max_daily_ml`, `max_run_s`, `flow_ml_per_min` must
  be finite, > 0 (or ≥ 0 for optional values) and must not be bool/NaN/Inf.
- `estimated_run_s` is `floor`ed — never exceeds configured limits.
- `min_response_pct` is optional (defaults documented per profile).
- `low_tank_pct` must be 0–100 and is exclusive (value must exceed the minimum).
