# M3-D — Water Source and Flow Contract

**Status:** implemented (software-only simulation)
**Companion:** `M3_D_IRRIGATION_INPUT_CONTRACT.md`

---

## 1. Versioned water-source contract

Every water source is an explicit structured specification. Unknown/unsupported
sources fail closed. **No source is assumed sufficient by default.**

```json
{
  "type": "tank" | "network" | "alternative",
  "tank": {
    "level_pct": {"value": 80.0, "unit": "%", "timestamp": "<ISO>",
                  "quality": "ok", "source": "sensor"},
    "float_switch": {"state": "closed" | "open",
                     "polarity": "closed_when_sufficient" | "closed_when_low",
                     "timestamp": "<ISO>", "quality": "ok", "source": "switch"}
  },
  "network": {"availability": "available" | "unavailable" | "unknown",
              "timestamp": "<ISO>", "quality": "ok", "source": "supply_meter"},
  "alternative": {"name": "well" | "pond" | "piped_water" | "manual_supply" |
                          "community_supply" | "surface_water" | "tank_transfer",
                  "availability": "available" | "unavailable" | "unknown" | "faulted",
                  "timestamp": "<ISO>", "quality": "ok", "source": "source_label"}
}
```

### Tank — continuous level (`level_pct`)

- Recognized only when `unit == "%"`.
- Value must be finite (NaN/Inf/bool/string rejected).
- `low_tank_pct` (default 5%) is the minimum; at or below it → unavailable.
- Stale beyond `tank_max_age_s` (default 600s) → stale (blocked, never available).
- Future timestamps → unknown (rejected as invalid evidence).

### Tank — float switch (`float_switch`)

- `polarity` is **required** and never inferred from the switch state.
- `state` must be `closed` or `open`.
- `closed_when_sufficient`: closed = sufficient, open = low/empty (blocked).
- `closed_when_low`: open = sufficient, closed = low/empty (blocked).
- A switch never fabricates a percentage; it is never reported as a continuous value.

### Network

- No tank-level interlocks apply.
- `availability` must be explicit; `unknown` is NEVER sufficient (blocked).
- Stale/future/quality-faulted evidence blocks.

### Alternative

- `name` must be in the explicitly supported set; anything else fails closed.
- `availability` must be explicit; `unknown`/`faulted` block.

### Provenance

The resolved provenance contains `type`, `mode` (`continuous_pct` |
`float_switch`), `level_pct` (continuous only), `state`, `polarity` (switch only),
`freshness_seconds`, `quality`, `source`. Float-switch provenance includes a
`switch_is_not_a_continuous_percentage: true` marker.

## 2. Flow contract

### In-decision (recommendation path)

- Selected dose = `min(dose_ml, max_daily_ml - daily_used_ml, max_cycle_ml - cycle_used_ml)`.
- Estimated run = `dose / flow_ml_per_min * 60`.
- Run is capped at `max_run_s` (dose re-derived to fit the cap).
- `floor` rounding — never exceeds configured limits.
- `actual_flow_ml` (post-dose) triggers **flow-fault detection** when the post-dose
  moisture response is beneath the `min_response_pct` plausibility level.

### In-lifecycle (simulation confirmation)

- Confirmation requires compatible simulated evidence (see
  `M3_D_PUMP_SIMULATION_STATE_MACHINE.md`).
- A tolerance window (default 15% of the reservation) is enforced.
  Under- or over-delivery within the window → `confirmed`; outside → `failed`
  (with the reservation reclassified to `uncertain_ml`).
- `actual_flow_ml` in the decision path is never reused as proof that water
  was delivered; both paths are software-only and never indicate physical flow.

### Flow feedback validation (recommendation)

- When `require_flow_feedback=true`, `actual_flow_ml` must be present and finite > 0;
  absent/invalid feedback → `blocked_flow_feedback`.
- Without the guard, a missing actual flow is not a simulated delivery proof.
