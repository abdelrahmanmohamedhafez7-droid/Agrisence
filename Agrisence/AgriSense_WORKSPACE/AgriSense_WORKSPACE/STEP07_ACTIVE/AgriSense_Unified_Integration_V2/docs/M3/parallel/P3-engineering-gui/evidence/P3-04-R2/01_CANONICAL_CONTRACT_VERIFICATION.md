# P3-04-R2 — Canonical journey contract verification

## Immutable source

Read at `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`:

* `api/unified_workflow.py` — `WorkflowRequest` (lines 69–250),
  `_result` (lines 960–1405), `evaluate_workflow` (lines 1407–1416).
* `config/workflow_graph.json` — six journey plans and their node sequences.
* `docs/M3/parallel/P3-engineering-gui/READ_ONLY_ADAPTER_ALLOWLIST.json` (v3) —
  used only to state what the read-only adapter may read; explicitly **not**
  used as the request schema.

## Field inventory (25 fields)

| Field | Schema status | Default | Journey-conditional rule |
| --- | --- | --- | --- |
| `environment` | required | — | `open_field` or `greenhouse` |
| `scenario` | required | — | `recommend_crop`, `plant_selected_crop`, `monitor_existing_crop` |
| `crop` | optional | `null` | required (non-blank, enabled, environment-supported) for plant/monitor; must be absent for recommend |
| `soil` | optional | `null` | required object for pre-planting; optional in monitoring (absence → `awaiting_7in1_soil_sensor_data`) |
| `soil_type` | optional | `null` | descriptor |
| `growing_medium` | optional | `null` | descriptor |
| `measurement_methods` | optional | `{}` | method map |
| `weather` | optional | `null` | injected payload wins over provider |
| `greenhouse_observations` | optional | `null` | rejected in `open_field` |
| `stage` | optional | `"vegetative"` | free string |
| `run_climate_cycle` | optional | `false` | greenhouse + monitoring only |
| `climate_context` | optional | `null` | greenhouse monitoring |
| `disease_model_version` | optional | `null` | monitoring only |
| `weather_source` | optional | `null` | `fixture` or `http` |
| `weather_region` | optional | `null` | live weather hint |
| `weather_latitude` | optional | `null` | live weather hint |
| `weather_longitude` | optional | `null` | live weather hint |
| `farm` | optional | `null` | non-blank scope identity |
| `plot` | optional | `null` | non-blank scope identity |
| `month` | optional | `null` | integer 1..12, booleans rejected |
| `farm_region` | optional | `null` | non-blank, labelled unverified |
| `planting_date` | optional | `null` | ISO-8601 `YYYY-MM-DD` |
| `planting_intent` | optional | `null` | four-value enum; `perennial_establishment` rejected for monitoring |
| `greenhouse_capability` | optional | `null` | greenhouse only |
| `irrigation` | optional | `null` | monitoring only; `water_source` xor `water_level`; strict boolean simulation double opt-in |

## Conditional execution facts confirmed in source

* `recommend_crop` **rejects** a supplied crop; plant/monitor **reject** a missing
  crop (`validate_scenario`).
* Pre-planting scenarios require a soil object; monitoring does not.
* `open_field` rejects `greenhouse_observations` and `run_climate_cycle`.
* `run_climate_cycle` is rejected outside greenhouse monitoring.
* `disease_model_version` is monitoring-only.
* `irrigation` is monitoring-only; open-field evaluation additionally requires
  `simulation=true` plus `simulation_confirmed=true`; the production path is
  greenhouse-only and is evaluate-only (`pump_command_sent: false`).
* Pre-planting journeys execute R1 + R2 and report `rule3_control`,
  `rule4_irrigation`, `disease_model` and `rule5_disease` as skipped.
* Greenhouse monitoring executes the climate model / R3 only when
  `run_climate_cycle` is true; six cadenced readings are required.
* Disease inference requires a real leaf image and a registered model.

## Deliverables

* `engineering_gui/src/domain/journeyContract.js` — `CANONICAL_REQUEST_SCHEMA`,
  `CANONICAL_COMPONENT_MAP`, `buildCanonicalContractRecord()`; existing
  `JOURNEY_CONTRACTS` entries now carry `canonicalSource`,
  `canonicalRequirements` and `unavailableComponents`.
* `CANONICAL_JOURNEY_CONTRACT.json` — machine-readable record, mirrored under
  `engineering_gui/src/domain/` and verified byte-identical by
  `tests/canonicalContract.test.mjs`.
* `pages/journeys.js` — contract row now shows the canonical source pin, the
  canonical required inputs and the capabilities that are not executable here.
* `tests/canonicalContract.test.mjs` — 8 tests covering the 25-field inventory,
  required/optional/default distinctions, six journeys, source pin, JSON parity,
  absence of actuation/inference claims, unchanged fixture matching and the
  rendered source pin.

No new backend endpoint, model execution or physical actuation was introduced;
`READ_ONLY_BACKEND` remains disabled.
